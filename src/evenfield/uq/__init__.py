"""Joint uncertainty for v2: one sample set of weather, initial depletion and soil parameters, rolled out through
FAO-56 and coupled to the calibrated ST-FusionNet marginals, from which every reported probability is derived.

* :mod:`evenfield.uq.weather_samples`: whole 7-day forecast-error trajectories from past as-issued forecasts;
* :mod:`evenfield.uq.joint`: the joint sampler, the physics rollouts and ensemble copula coupling;
* :mod:`evenfield.uq.events`: stress events and their probabilities;
* :mod:`evenfield.uq.names`: the stable names and their English and Urdu labels;
* :mod:`evenfield.uq.scores`: energy and variogram scores for the held-out comparison.
"""
