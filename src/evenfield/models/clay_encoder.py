"""Frozen Clay v1.5 encoder: Sentinel-2 foundation-model embeddings as an extra input stream.

This is an inference-only re-implementation of the Clay Foundation Model v1.5 encoder
(https://github.com/Clay-foundation/model, Apache-2.0; weights at huggingface.co/made-with-clay/Clay,
Apache-2.0). It reproduces the original module names, so the published checkpoint loads with
``strict=True``. Any architectural mismatch therefore fails loudly instead of silently.

* Dynamic, wavelength-conditioned patch embedding (from DOFA, arXiv:2403.15356). A small transformer
  turns the band wavelengths into the convolution weights, so any subset of bands works. We feed the
  8 Sentinel-2 bands Phase 1 fetches.
* ViT-L backbone (dim 1024, depth 24, 16 heads of 64, MLP x4, patch 8): 311.4 M parameters.
* 2-D sin-cos position encoding scaled by GSD, plus week/hour and lat/lon sin-cos metadata.

The original code depends on einops, timm and lightning; this version needs only PyTorch. The
checkpoint is opened with ``torch.load(weights_only=True)``, so no pickled code is executed.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F
from torch import nn

from evenfield.core.config import PROJECT_ROOT

CLAY_CHECKPOINT = PROJECT_ROOT / "data" / "models" / "clay-v1.5.ckpt"
CLAY_SHA256 = "21432069250b9b3f9a65ffd0071c5ad56b793247285ab0604edf7f531d4798d0"  # HF LFS oid

# Clay configs/metadata.yaml, sentinel-2-l2a (reflectance x 10 000), for the bands EvenField fetches
S2_CLAY_BANDS = {  # ours -> (clay name, mean, std, wavelength um)
    "B02": ("blue", 1105.0, 1809.0, 0.493),
    "B03": ("green", 1355.0, 1757.0, 0.560),
    "B04": ("red", 1552.0, 1888.0, 0.665),
    "B05": ("rededge1", 1887.0, 1870.0, 0.704),
    "B08": ("nir", 2743.0, 1742.0, 0.842),
    "B8A": ("nir08", 2785.0, 1648.0, 0.865),
    "B11": ("swir16", 2388.0, 1470.0, 1.610),
    "B12": ("swir22", 1835.0, 1379.0, 2.190),
}


# =============================================================================== encodings
def posemb_sincos_1d(waves: torch.Tensor, dim: int, temperature: float = 10000.0) -> torch.Tensor:
    omega = torch.arange(dim // 2, device=waves.device) / (dim // 2 - 1)
    omega = 1.0 / (temperature**omega)
    scaled = waves[:, None] * omega[None, :]
    return torch.cat((scaled.sin(), scaled.cos()), dim=1)


def posemb_sincos_2d_with_gsd(
    h: int, w: int, dim: int, gsd: torch.Tensor, temperature: float = 10000.0
) -> torch.Tensor:
    y, x = torch.meshgrid(torch.arange(h), torch.arange(w), indexing="ij")
    omega = torch.arange(dim // 4) / (dim // 4 - 1)
    omega = 1.0 / (temperature ** (2 * omega / dim)) * (gsd.cpu() / 1.0)
    y = y.flatten()[:, None] * omega[None, :]
    x = x.flatten()[:, None] * omega[None, :]
    return torch.cat((x.sin(), x.cos(), y.sin(), y.cos()), dim=1)


# =============================================================================== dynamic embedding
class FCBlock(nn.Module):
    def __init__(self, size: int) -> None:
        super().__init__()
        self.l1 = nn.Linear(size, size)
        self.l2 = nn.Linear(size, size)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + F.gelu(self.l2(F.gelu(self.l1(x))))


class WavesTransformer(nn.Module):
    def __init__(self, wave_dim: int, output_dim: int, num_latent_tokens: int, embed_dim: int) -> None:
        super().__init__()
        self.num_latent_tokens = num_latent_tokens
        layer = nn.TransformerEncoderLayer(
            d_model=wave_dim, nhead=4, activation="gelu", dropout=0, norm_first=False, batch_first=True
        )
        self.encoder = nn.TransformerEncoder(layer, 1, enable_nested_tensor=False)
        self.fc_weight = nn.Linear(wave_dim, output_dim)
        self.fc_bias = nn.Linear(wave_dim, embed_dim)
        self.weight_tokens = nn.Parameter(torch.zeros(num_latent_tokens, wave_dim))
        self.bias_token = nn.Parameter(torch.zeros(1, wave_dim))

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        x = torch.cat([self.weight_tokens, x, self.bias_token], dim=0)
        out = self.encoder(x)
        n = self.num_latent_tokens
        weights = self.fc_weight(out[n:-1] + x[n:-1])
        return weights, self.fc_bias(out[-1])


class DynamicEmbedding(nn.Module):
    def __init__(self, wave_dim: int, num_latent_tokens: int, patch_size: int, embed_dim: int) -> None:
        super().__init__()
        self.wave_dim, self.patch_size, self.embed_dim = wave_dim, patch_size, embed_dim
        self.weight_generator = WavesTransformer(wave_dim, patch_size**2 * embed_dim, num_latent_tokens, embed_dim)
        self.fclayer = FCBlock(wave_dim)

    def forward(self, pixels: torch.Tensor, waves: torch.Tensor) -> torch.Tensor:
        w = self.fclayer(posemb_sincos_1d(waves, self.wave_dim).to(pixels.device))
        weight, bias = self.weight_generator(w)  # (C_in, k*k*D), (D,)
        k = self.patch_size
        kernel = weight.reshape(weight.shape[0], self.embed_dim, k, k).permute(1, 0, 2, 3)  # (D, C_in, k, k)
        out = F.conv2d(pixels, kernel * 0.02, bias=bias, stride=k)  # (B, D, H/k, W/k)
        return out.flatten(2).transpose(1, 2)  # (B, L, D)


# =============================================================================== ViT backbone (vit-pytorch naming)
class FeedForward(nn.Module):
    def __init__(self, dim: int, hidden: int) -> None:
        super().__init__()
        self.net = nn.Sequential(nn.LayerNorm(dim), nn.Linear(dim, hidden), nn.GELU(), nn.Linear(hidden, dim))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


class Attention(nn.Module):
    def __init__(self, dim: int, heads: int, dim_head: int) -> None:
        super().__init__()
        self.heads = heads
        self.norm = nn.LayerNorm(dim)
        self.to_qkv = nn.Linear(dim, heads * dim_head * 3, bias=False)
        self.to_out = nn.Linear(heads * dim_head, dim, bias=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        b, n, _ = x.shape
        q, k, v = self.to_qkv(self.norm(x)).view(b, n, 3, self.heads, -1).permute(2, 0, 3, 1, 4)
        o = F.scaled_dot_product_attention(q, k, v)
        return self.to_out(o.transpose(1, 2).reshape(b, n, -1))


class Transformer(nn.Module):
    def __init__(self, dim: int, depth: int, heads: int, dim_head: int, mlp_dim: int) -> None:
        super().__init__()
        self.norm = nn.LayerNorm(dim)
        self.layers = nn.ModuleList(
            [nn.ModuleList([Attention(dim, heads, dim_head), FeedForward(dim, mlp_dim)]) for _ in range(depth)]
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        for attn, ff in self.layers:
            x = attn(x) + x
            x = ff(x) + x
        return self.norm(x)


class ClayEncoder(nn.Module):
    """Clay v1.5 ``Encoder`` with masking disabled (mask_ratio 0, no shuffle) for embedding extraction."""

    def __init__(
        self,
        dim: int = 1024,
        depth: int = 24,
        heads: int = 16,
        dim_head: int = 64,
        mlp_ratio: float = 4.0,
        patch_size: int = 8,
    ) -> None:
        super().__init__()
        self.dim, self.patch_size = dim, patch_size
        self.cls_token = nn.Parameter(torch.zeros(1, 1, dim))
        self.patch_embedding = DynamicEmbedding(
            wave_dim=128, num_latent_tokens=128, patch_size=patch_size, embed_dim=dim
        )
        self.transformer = Transformer(dim, depth, heads, dim_head, int(dim * mlp_ratio))

    def forward(
        self, pixels: torch.Tensor, time: torch.Tensor, latlon: torch.Tensor, gsd: torch.Tensor, waves: torch.Tensor
    ) -> torch.Tensor:
        """Returns (B, 1 + L, D): the class token followed by patch tokens in row-major order."""
        patches = self.patch_embedding(pixels, waves)
        b, n, _ = patches.shape
        g = math.isqrt(n)
        pos = posemb_sincos_2d_with_gsd(g, g, self.dim - 8, gsd).to(patches)
        meta = torch.cat([time, latlon], dim=-1).to(patches)  # (B, 8)
        enc = torch.cat([pos[None].expand(b, -1, -1), meta[:, None, :].expand(-1, n, -1)], dim=-1)
        x = torch.cat([self.cls_token.expand(b, -1, -1).to(patches), patches + enc], dim=1)
        return self.transformer(x)


def load_clay_encoder(path: Path = CLAY_CHECKPOINT, device: str = "cuda") -> ClayEncoder:
    ck = torch.load(path, map_location="cpu", weights_only=True, mmap=True)
    prefix = "model.encoder."
    sd = {k[len(prefix) :]: v for k, v in ck["state_dict"].items() if k.startswith(prefix)}
    hp = ck.get("hyper_parameters", {})
    if hp.get("model_size") != "large" or hp.get("patch_size") != 8:
        raise ValueError(f"unexpected Clay checkpoint hyper-parameters: {hp}")
    enc = ClayEncoder()
    enc.load_state_dict(sd, strict=True)
    return enc.eval().to(device)


# =============================================================================== metadata encodings (Clay docs)
def time_encoding(ts: pd.DatetimeIndex) -> np.ndarray:
    week = ts.isocalendar().week.to_numpy().astype(float) * 2 * np.pi / 52
    hour = ts.hour.to_numpy().astype(float) * 2 * np.pi / 24
    return np.stack([np.sin(week), np.cos(week), np.sin(hour), np.cos(hour)], axis=1).astype(np.float32)


def latlon_encoding(lat: float, lon: float) -> np.ndarray:
    la, lo = math.radians(lat), math.radians(lon)
    return np.array([math.sin(la), math.cos(la), math.sin(lo), math.cos(lo)], dtype=np.float32)


def normalise_s2(refl: np.ndarray, bands: tuple[str, ...]) -> np.ndarray:
    """(T, C, H, W) BOA reflectance -> Clay's standardised DN space; invalid pixels -> 0 (the band mean)."""
    mean = np.array([S2_CLAY_BANDS[b][1] for b in bands], dtype=np.float32)[None, :, None, None]
    std = np.array([S2_CLAY_BANDS[b][2] for b in bands], dtype=np.float32)[None, :, None, None]
    x = (refl * 10_000.0 - mean) / std
    return np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)


def wavelengths(bands: tuple[str, ...]) -> torch.Tensor:
    return torch.tensor([S2_CLAY_BANDS[b][3] for b in bands], dtype=torch.float32)
