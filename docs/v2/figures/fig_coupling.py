"""Figure: the held-out comparison of how the per-patch forecasts are coupled into joint samples (Hafizabad and
Sanghar, never seen in training): energy score and variogram score (lower is better) for ensemble copula coupling
(ECC), independent patches and comonotone patches, with bootstrap 95 % intervals. Values from the registry
(uq.heldout.*); writes docs/assets/v2_fig_coupling.png."""

from __future__ import annotations

from common import ASSETS, GREY, GRID, INK, INK2, SAVINGS, SURFACE, _style, registry
from matplotlib import pyplot as plt

COUPLINGS = [("ecc", "ECC (used)"), ("independent", "independent"), ("comonotone", "comonotone")]


def main() -> None:
    _style()
    reg = registry()
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.0), facecolor=SURFACE)
    for ax, (sc, title, fmt) in zip(
        axes, (("es", "energy score (mm)", "{:,.1f}"), ("vs", "variogram score, p = 0.5", "{:,.0f}")), strict=True
    ):
        vals = [reg[f"uq.heldout.{sc}.{c}"] for c, _ in COUPLINGS]
        y = list(range(len(vals)))[::-1]
        for yi, e, (c, _) in zip(y, vals, COUPLINGS, strict=True):
            lo, hi = e.interval or (e.value, e.value)
            ax.barh(yi, e.value, color=SAVINGS if c == "ecc" else GREY, height=0.55)
            ax.plot([lo, hi], [yi, yi], color=INK, lw=1.2)
            ax.text(hi * 1.01, yi, fmt.format(e.value), va="center", fontsize=8.5, color=INK)
        lo_all = min(e.interval[0] for e in vals if e.interval) * 0.9
        hi_all = max(e.interval[1] for e in vals if e.interval) * 1.12
        ax.set_xlim(lo_all, hi_all)
        ax.set_yticks(y)
        ax.set_yticklabels([lab for _, lab in COUPLINGS], color=INK, fontsize=9)
        ax.set_title(title + " · lower is better", color=INK, fontsize=10, loc="left")
        ax.set_facecolor(SURFACE)
        ax.grid(axis="x", color=GRID, lw=0.6)
        ax.tick_params(axis="x", colors=INK2, labelsize=8)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    n = reg["uq.heldout.n_chip_anchors"].value
    fig.suptitle(
        f"Held-out coupling comparison, {n:,} chip-anchors in Hafizabad and Sanghar",
        color=INK,
        fontsize=11,
        x=0.01,
        ha="left",
    )
    fig.tight_layout()
    out = ASSETS / "v2_fig_coupling.png"
    fig.savefig(out, dpi=150, bbox_inches="tight", facecolor=SURFACE)
    print(out)


if __name__ == "__main__":
    main()
