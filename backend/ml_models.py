"""ML model wrappers and outcome-driven ensemble for trading bots.

Every model outputs p_up: the probability that price hits +barrier before
-barrier (barrier = a percent move you choose, e.g. 1.5 x ATR / price).
Train offline with train_model.py so the training label means the same thing.

Usage:
    sig = ensemble.predict(features, barrier_pct=0.012)
    # store sig with the symbol; trade only if sig.side != "hold"
    ...later, when EITHER barrier is hit (or the horizon expires)...
    ensemble.record_outcome(sig, went_up=True)
    ensemble.save_state("ensemble_state.json")

Call record_outcome for EVERY prediction, including holds. That is how the
ensemble learns and calibrates.
"""
from __future__ import annotations

import json
import logging
import math
import os
import pickle
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

log = logging.getLogger(__name__)

_EPS = 1e-6


def _clip(p: float) -> float:
    return min(1.0 - _EPS, max(_EPS, p))


def _logit(p: float) -> float:
    p = _clip(p)
    return math.log(p / (1.0 - p))


def _sigmoid(z: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


def _logloss(p: float, y: int) -> float:
    p = _clip(p)
    return -math.log(p if y else 1.0 - p)


@dataclass
class ModelSignal:
    side: str                      # "buy", "sell", "hold"
    confidence: float              # probability that `side` wins, 0..1
    model: str
    model_details: list[dict] = field(default_factory=list)
    p_up: Optional[float] = None   # None = model unavailable
    raw_p_up: Optional[float] = None
    raw_side: str = "hold"         # direction before the trade gate
    expected_value: float = 0.0    # net of costs, as a fraction of position
    reason: str = ""
    features: dict = field(default_factory=dict)
    resolved: bool = False


class BaseModel:
    """Subclasses implement _prob_up(features) -> float or None."""
    name: str = "base"

    def __init__(self, window: int = 300):
        self._losses: deque = deque(maxlen=window)
        self._hits: deque = deque(maxlen=window)
        self._warned = False

    def _prob_up(self, features: dict) -> Optional[float]:
        raise NotImplementedError

    def predict(self, features: dict) -> ModelSignal:
        try:
            p = self._prob_up(features)
            if p is not None and not 0.0 <= p <= 1.0:   # also catches NaN
                raise ValueError(f"output {p} is not a probability")
        except Exception as exc:
            if not self._warned:
                log.warning("%s prediction failed: %s", self.name, exc)
                self._warned = True
            p = None
        if p is None:
            return ModelSignal("hold", 0.0, self.name)
        side = "buy" if p > 0.5 else ("sell" if p < 0.5 else "hold")
        return ModelSignal(side, max(p, 1.0 - p), self.name, p_up=p)

    def observe(self, p_up: float, went_up: bool) -> None:
        """Score this model on its OWN earlier prediction."""
        self._losses.append(_logloss(p_up, int(went_up)))
        if p_up != 0.5:
            self._hits.append(int((p_up > 0.5) == went_up))

    def learn(self, features: dict, went_up: bool) -> None:
        pass

    def accuracy(self) -> float:
        return sum(self._hits) / len(self._hits) if self._hits else 0.5

    def mean_logloss(self) -> float:
        return sum(self._losses) / len(self._losses) if self._losses else math.log(2)

    def samples(self) -> int:
        return len(self._losses)

    def get_performance_metrics(self) -> dict:
        """Return detailed performance metrics."""
        if not self._losses:
            return {
                "accuracy": 0.5,
                "logloss": math.log(2),
                "samples": 0,
                "sharpe_ratio": 0.0,
                "max_drawdown": 0.0,
                "win_streak": 0,
                "loss_streak": 0,
                "profit_factor": 0.0,
            }
        
        hits = list(self._hits)
        wins = sum(hits)
        total = len(hits)
        accuracy = wins / total if total else 0.5
        
        # Calculate Sharpe ratio (simplified)
        avg_logloss = self.mean_logloss()
        sharpe = (math.log(2) - avg_logloss) / (math.log(2) * 0.1) if avg_logloss > 0 else 0.0
        
        # Calculate max drawdown
        cumulative = 0
        peak = 0
        max_dd = 0.0
        for h in hits:
            cumulative += 1 if h else -1
            peak = max(peak, cumulative)
            dd = peak - cumulative
            max_dd = max(max_dd, dd)
        
        # Calculate streaks
        win_streak = loss_streak = 0
        current_streak = 0
        for h in hits:
            if h:
                current_streak = current_streak + 1 if current_streak > 0 else 1
                win_streak = max(win_streak, current_streak)
            else:
                current_streak = current_streak - 1 if current_streak < 0 else -1
                loss_streak = max(loss_streak, abs(current_streak))
        
        # Calculate profit factor
        win_trades = wins
        loss_trades = total - wins
        profit_factor = win_trades / loss_trades if loss_trades > 0 else 0.0
        
        return {
            "accuracy": accuracy,
            "logloss": avg_logloss,
            "samples": total,
            "sharpe_ratio": sharpe,
            "max_drawdown": max_dd,
            "win_streak": win_streak,
            "loss_streak": loss_streak,
            "profit_factor": profit_factor,
        }


class LightGBMModel(BaseModel):
    """Binary-objective LightGBM booster."""
    name = "lightgbm"

    def __init__(self, model_path: Optional[str] = None, window: int = 300):
        super().__init__(window)
        self.model = None
        self.feature_names: list[str] = []
        if model_path:
            try:
                import lightgbm as lgb
                self.model = lgb.Booster(model_file=model_path)
                self.feature_names = self.model.feature_name()
            except Exception as exc:
                log.error("LightGBM model not loaded from %s: %s", model_path, exc)

    def _prob_up(self, features):
        if self.model is None:
            return None
        import numpy as np
        missing = [f for f in self.feature_names if f not in features]
        if missing:   # silently filling 0.0 produces confident nonsense
            raise KeyError(f"missing features: {missing[:5]}")
        x = np.array([[features[f] for f in self.feature_names]], dtype=float)
        return float(self.model.predict(x)[0])


class RiverModel(BaseModel):
    """Online logistic regression with feature scaling."""
    name = "river"

    def __init__(self, window: int = 300, warmup: int = 200):
        super().__init__(window)
        self.warmup = warmup
        self.n_learned = 0
        self.model = None
        try:
            from river import linear_model, optim, preprocessing
            self.model = preprocessing.StandardScaler() | linear_model.LogisticRegression(
                optimizer=optim.SGD(0.01), l2=0.001)
        except Exception as exc:
            log.warning("River unavailable: %s", exc)

    def _prob_up(self, features):
        if self.model is None or self.n_learned < self.warmup:
            return None
        return float(self.model.predict_proba_one(features).get(True, 0.5))

    def learn(self, features, went_up):
        if self.model is None or not features:
            return
        clean = {k: float(v) for k, v in features.items() if math.isfinite(float(v))}
        self.model.learn_one(clean, bool(went_up))
        self.n_learned += 1

    def learn_one(self, features: dict, label: int) -> None:
        """For pre-training on history before going live."""
        self.learn(features, bool(label))

    def save(self, path: str) -> None:
        with open(path, "wb") as fh:
            pickle.dump((self.model, self.n_learned), fh)

    def load(self, path: str) -> None:
        """Only load files this bot wrote itself (pickle can run code)."""
        if os.path.exists(path):
            with open(path, "rb") as fh:
                self.model, self.n_learned = pickle.load(fh)


class OnlineRiverModel(BaseModel):
    """Online river classifier; `kind` picks the algorithm so the ensemble
    gets genuinely different biases (logistic vs tree vs naive bayes)."""

    def __init__(self, kind: str = "tree", window: int = 300, warmup: int = 50):
        super().__init__(window)
        self.kind = kind
        self.name = f"river_{kind}"
        self.warmup = warmup
        self.n_learned = 0
        self.model = None
        try:
            if kind == "tree":
                from river import tree
                self.model = tree.HoeffdingTreeClassifier(
                    grace_period=50, delta=1e-4)
            elif kind == "nb":
                from river import naive_bayes
                self.model = naive_bayes.GaussianNB()
            else:
                raise ValueError(f"unknown kind {kind}")
        except Exception as exc:
            log.warning("river %s model unavailable: %s", kind, exc)

    @staticmethod
    def _clean(features: dict) -> dict:
        return {k: float(v) for k, v in features.items()
                if math.isfinite(float(v))}

    def _prob_up(self, features):
        if self.model is None or self.n_learned < self.warmup:
            return None
        proba = self.model.predict_proba_one(self._clean(features))
        if not proba:
            return None
        return float(proba.get(True, 0.5))

    def learn(self, features, went_up):
        if self.model is None or not features:
            return
        self.model.learn_one(self._clean(features), bool(went_up))
        self.n_learned += 1

    def save(self, path: str) -> None:
        with open(path, "wb") as fh:
            pickle.dump((self.model, self.n_learned), fh)

    def load(self, path: str) -> None:
        """Only load files this bot wrote itself (pickle can run code)."""
        if os.path.exists(path):
            with open(path, "rb") as fh:
                self.model, self.n_learned = pickle.load(fh)


class ONNXModel(BaseModel):
    """ONNX Runtime wrapper.

    feature_names must be the exact training column order. The first output
    must be P(up), or [P(down), P(up)]. Set output_is_logit for raw logits.
    """
    name = "onnx"

    def __init__(self, model_path: Optional[str] = None,
                 feature_names: Optional[list[str]] = None,
                 output_is_logit: bool = False, window: int = 300):
        super().__init__(window)
        self.session = None
        self.input_name = None
        self.feature_names = list(feature_names or [])
        self.output_is_logit = output_is_logit
        if model_path:
            if not self.feature_names:
                raise ValueError("ONNXModel needs feature_names in training order")
            try:
                import onnxruntime as ort
                self.session = ort.InferenceSession(model_path)
                self.input_name = self.session.get_inputs()[0].name
            except Exception as exc:
                log.error("ONNX model not loaded from %s: %s", model_path, exc)

    def _prob_up(self, features):
        if self.session is None:
            return None
        import numpy as np
        x = np.array([[features[f] for f in self.feature_names]], dtype=np.float32)
        out = np.asarray(self.session.run(None, {self.input_name: x})[0]).reshape(-1)
        if out.size not in (1, 2):
            raise ValueError(f"expected 1 or 2 outputs, got {out.size}")
        if self.output_is_logit:
            return _sigmoid(float(out[-1] - out[0]) if out.size == 2 else float(out[0]))
        return float(out[-1])


class Calibrator:
    """Platt scaling fitted on recent real outcomes: p = sigmoid(a*logit + b)."""

    def __init__(self, window: int = 1000, min_samples: int = 200, refit_every: int = 25):
        self.data: deque = deque(maxlen=window)
        self.min_samples = min_samples
        self.refit_every = refit_every
        self.a, self.b = 1.0, 0.0
        self._since = 0

    def add(self, raw_p: float, went_up: bool) -> None:
        self.data.append((_logit(raw_p), int(went_up)))
        self._since += 1
        if len(self.data) >= self.min_samples and self._since >= self.refit_every:
            self.fit()

    def fit(self, ridge: float = 1.0) -> None:
        a, b = 1.0, 0.0
        for _ in range(25):                      # Newton steps
            ga, gb = ridge * (a - 1.0), ridge * b
            haa, hbb, hab = ridge, ridge, 0.0
            for x, y in self.data:
                p = _sigmoid(a * x + b)
                w = p * (1.0 - p)
                ga += (p - y) * x
                gb += p - y
                haa += w * x * x
                hbb += w
                hab += w * x
            det = haa * hbb - hab * hab
            if det <= 1e-12:
                break
            a -= (hbb * ga - hab * gb) / det
            b -= (haa * gb - hab * ga) / det
        self.a = max(0.0, min(5.0, a))           # never invert the signal
        self.b = max(-1.0, min(1.0, b))
        self._since = 0

    def __call__(self, p: float) -> float:
        return _sigmoid(self.a * _logit(p) + self.b)


class Ensemble:
    """Log-odds blend of model probabilities with a cost-aware trade gate.

    A trade needs ALL of:
      * at least min_outcomes resolved predictions (shadow period)
      * calibrated win probability >= min_confidence
      * expected value after costs >= min_edge
    """

    def __init__(self, models: Optional[list[BaseModel]] = None,
                 min_confidence: float = 0.55,
                 adaptation_rate: float = 0.1,
                 round_trip_cost: float = 0.0025,   # fees both sides + slippage
                 min_edge: float = 0.0005,
                 min_outcomes: int = 200,
                 calibrator: Optional[Calibrator] = None,
                 enable_dynamic_weighting: bool = True,
                 enable_regime_detection: bool = True):
        self.models: list[BaseModel] = list(models or [])
        self.min_confidence = min_confidence
        self.adaptation_rate = adaptation_rate
        self.round_trip_cost = round_trip_cost
        self.min_edge = min_edge
        self.min_outcomes = min_outcomes
        self.calibrator = calibrator or Calibrator()
        self.n_outcomes = 0
        self._hits: deque = deque(maxlen=300)
        self.enable_dynamic_weighting = enable_dynamic_weighting
        self.enable_regime_detection = enable_regime_detection
        
        # Market regime detection
        self.regime_history: deque = deque(maxlen=100)
        self.current_regime = "neutral"
        self.regime_changes = 0
        
        # Model performance tracking for dynamic weighting
        self.model_performance_history: dict[str, deque] = {
            m.name: deque(maxlen=50) for m in self.models
        }

    def add_model(self, model: BaseModel) -> None:
        self.models.append(model)
        self.model_performance_history[model.name] = deque(maxlen=50)

    def _model_weight(self, model: BaseModel) -> float:
        """Lower recent log loss gives more weight. Shrunk while data is thin."""
        if not self.enable_dynamic_weighting:
            n = model.samples()
            skill = (math.log(2) - model.mean_logloss()) * min(n, 100)
            return math.exp(max(-5.0, min(5.0, self.adaptation_rate * 10 * skill)))
        
        # Dynamic weighting based on recent performance metrics
        metrics = model.get_performance_metrics()
        
        # Combined score: accuracy + sharpe ratio - max drawdown
        n = metrics["samples"]
        if n < 20:
            # Not enough data, use base weight
            skill = (math.log(2) - metrics["logloss"]) * min(n, 100)
            return math.exp(max(-5.0, min(5.0, self.adaptation_rate * 10 * skill)))
        
        # Weight components
        accuracy_weight = metrics["accuracy"] * 2.0
        sharpe_weight = min(metrics["sharpe_ratio"], 5.0) * 0.5
        drawdown_penalty = min(metrics["max_drawdown"], 10.0) * 0.3
        profit_factor_bonus = min(metrics["profit_factor"], 3.0) * 0.2
        
        combined_score = accuracy_weight + sharpe_weight - drawdown_penalty + profit_factor_bonus
        # Recency: reward/penalize on the last ~30 resolved outcomes so a
        # model that was hot long ago but decayed loses weight quickly.
        hist = self.model_performance_history.get(model.name)
        if hist:
            recent = list(hist)[-30:]
            if len(recent) >= 10:
                recent_acc = sum(h.get("correct", 0) for h in recent) / len(recent)
                combined_score += (recent_acc - 0.5) * 3.0
        return math.exp(max(-5.0, min(5.0, combined_score * self.adaptation_rate)))

    def detect_market_regime(self, features: dict) -> str:
        """Detect current market regime based on features."""
        if not self.enable_regime_detection:
            return "neutral"
        
        # Extract key indicators from features
        change_24h = features.get("change_24h", 0)
        volatility = features.get("volatility", 0)
        sentiment = features.get("sentiment", 0)
        
        # Simple regime detection logic
        if change_24h > 5 and sentiment > 0.3:
            regime = "bullish_strong"
        elif change_24h > 2 and sentiment > 0.1:
            regime = "bullish_moderate"
        elif change_24h < -5 and sentiment < -0.3:
            regime = "bearish_strong"
        elif change_24h < -2 and sentiment < -0.1:
            regime = "bearish_moderate"
        elif abs(change_24h) < 1 and abs(sentiment) < 0.1:
            regime = "neutral_range"
        elif volatility > 0.02:
            regime = "high_volatility"
        else:
            regime = "neutral"
        
        # Track regime changes
        if regime != self.current_regime:
            self.regime_changes += 1
            self.regime_history.append({
                "from": self.current_regime,
                "to": regime,
                "timestamp": len(self.regime_history),
            })
            self.current_regime = regime
            log.info(f"Market regime changed: {self.current_regime}")
        
        return regime

    def get_regime_specific_params(self, regime: str) -> dict:
        """Return trading parameters adjusted for current regime."""
        params = {
            "min_confidence": self.min_confidence,
            "min_edge": self.min_edge,
            "position_multiplier": 1.0,
        }
        
        if regime == "bullish_strong":
            params["min_confidence"] = max(0.50, self.min_confidence - 0.05)
            params["position_multiplier"] = 1.5
        elif regime == "bullish_moderate":
            params["min_confidence"] = max(0.52, self.min_confidence - 0.03)
            params["position_multiplier"] = 1.2
        elif regime == "bearish_strong":
            params["min_confidence"] = min(0.60, self.min_confidence + 0.05)
            params["min_edge"] = self.min_edge + 0.001
            params["position_multiplier"] = 0.5
        elif regime == "bearish_moderate":
            params["min_confidence"] = min(0.58, self.min_confidence + 0.03)
            params["min_edge"] = self.min_edge + 0.0005
            params["position_multiplier"] = 0.8
        elif regime == "high_volatility":
            params["min_confidence"] = min(0.65, self.min_confidence + 0.10)
            params["min_edge"] = self.min_edge + 0.002
            params["position_multiplier"] = 0.6
        elif regime == "neutral_range":
            params["min_confidence"] = self.min_confidence
            params["position_multiplier"] = 1.0
        
        return params

    def predict(self, features: dict, barrier_pct: float,
                macro_score_val: float = 0.0,
                sentiment_score: float = 0.0) -> ModelSignal:
        if barrier_pct <= 0:
            raise ValueError("barrier_pct must be positive")
        
        # Detect market regime
        regime = self.detect_market_regime(features)
        regime_params = self.get_regime_specific_params(regime)
        
        details, num, den = [], 0.0, 0.0
        for m in self.models:
            s = m.predict(features)
            w = self._model_weight(m)
            details.append({"model": m.name, "side": s.side, "p_up": s.p_up,
                            "confidence": s.confidence, "weight": w,
                            "accuracy": m.accuracy(),
                            "metrics": m.get_performance_metrics()})
            if s.p_up is not None:               # undecided models count too
                num += w * _logit(s.p_up)
                den += w

        sig = ModelSignal("hold", 0.0, "ensemble", details, features=dict(features))
        if den == 0:
            sig.reason = "no model available"
            return sig

        sig.raw_p_up = _sigmoid(num / den)
        sig.p_up = self.calibrator(sig.raw_p_up)
        direction = 1 if sig.p_up >= 0.5 else -1
        sig.raw_side = "buy" if direction == 1 else "sell"
        sig.confidence = max(sig.p_up, 1.0 - sig.p_up)
        
        # Apply regime-specific parameters
        adjusted_barrier = barrier_pct * regime_params["position_multiplier"]
        sig.expected_value = (2 * sig.confidence - 1) * adjusted_barrier - self.round_trip_cost
        
        # Add regime to signal metadata
        sig.regime = regime
        sig.regime_params = regime_params

        # Macro and sentiment can only demand MORE edge, never add confidence.
        required = regime_params["min_edge"]
        if direction * macro_score_val < -0.3:
            required += 0.001
        if direction * sentiment_score < -0.2:
            required += 0.001

        if self.n_outcomes < self.min_outcomes:
            sig.reason = f"shadow period {self.n_outcomes}/{self.min_outcomes}"
        elif sig.confidence < regime_params["min_confidence"]:
            sig.reason = f"probability {sig.confidence:.3f} below {regime_params['min_confidence']:.3f}"
        elif sig.expected_value < required:
            sig.reason = f"net EV {sig.expected_value:+.4%} below {required:.4%}"
        else:
            sig.side, sig.reason = sig.raw_side, "passed"
        return sig

    def record_outcome(self, signal: ModelSignal, went_up: bool) -> None:
        """went_up: True if +barrier was hit first (or price ended higher)."""
        if signal.resolved:
            return
        signal.resolved = True
        by_name = {m.name: m for m in self.models}
        for d in signal.model_details:
            if d["p_up"] is not None and d["model"] in by_name:
                by_name[d["model"]].observe(d["p_up"], went_up)
                # Track performance history for dynamic weighting
                if d["model"] in self.model_performance_history:
                    self.model_performance_history[d["model"]].append({
                        "timestamp": self.n_outcomes,
                        "accuracy": by_name[d["model"]].accuracy(),
                        "logloss": by_name[d["model"]].mean_logloss(),
                        "samples": by_name[d["model"]].samples(),
                        "correct": int((d["p_up"] >= 0.5) == went_up),
                    })
        for m in self.models:
            m.learn(signal.features, went_up)
        if signal.raw_p_up is not None:
            self.calibrator.add(signal.raw_p_up, went_up)
            self._hits.append(int((signal.raw_side == "buy") == went_up))
            self.n_outcomes += 1

    def update_performance(self, correct: bool, side: str = "hold") -> None:
        """Old API. It cannot tell which model was right, so it is ignored."""
        log.warning("update_performance() is ignored; call record_outcome()")

    def ensemble_accuracy(self) -> float:
        return sum(self._hits) / len(self._hits) if self._hits else 0.5

    def get_ensemble_metrics(self) -> dict:
        """Return comprehensive ensemble performance metrics."""
        if not self._hits:
            return {
                "accuracy": 0.5,
                "total_predictions": 0,
                "current_regime": self.current_regime,
                "regime_changes": self.regime_changes,
                "models": {},
            }
        
        total_predictions = len(self._hits)
        accuracy = self.ensemble_accuracy()
        
        # Calculate ensemble-level metrics
        cumulative = 0
        peak = 0
        max_dd = 0.0
        for h in self._hits:
            cumulative += 1 if h else -1
            peak = max(peak, cumulative)
            dd = peak - cumulative
            max_dd = max(max_dd, dd)
        
        # Get individual model metrics
        model_metrics = {}
        for m in self.models:
            model_metrics[m.name] = m.get_performance_metrics()
        
        return {
            "accuracy": accuracy,
            "total_predictions": total_predictions,
            "max_drawdown": max_dd,
            "current_regime": self.current_regime,
            "regime_changes": self.regime_changes,
            "enable_dynamic_weighting": self.enable_dynamic_weighting,
            "enable_regime_detection": self.enable_regime_detection,
            "models": model_metrics,
            "calibrator": {
                "a": self.calibrator.a,
                "b": self.calibrator.b,
                "samples": len(self.calibrator.data),
            },
        }

    def get_best_model(self) -> tuple[str, dict] | None:
        """Return the name and metrics of the best performing model."""
        if not self.models:
            return None
        
        best_model = None
        best_score = -float('inf')
        
        for m in self.models:
            metrics = m.get_performance_metrics()
            # Combined score: accuracy + sharpe - drawdown
            score = metrics["accuracy"] + metrics["sharpe_ratio"] - metrics["max_drawdown"]
            if score > best_score and metrics["samples"] >= 20:
                best_score = score
                best_model = (m.name, metrics)
        
        return best_model

    def get_model_rankings(self) -> list[dict]:
        """Return models ranked by performance."""
        rankings = []
        for m in self.models:
            metrics = m.get_performance_metrics()
            if metrics["samples"] >= 10:
                combined_score = metrics["accuracy"] + metrics["sharpe_ratio"] - metrics["max_drawdown"]
                rankings.append({
                    "name": m.name,
                    "accuracy": metrics["accuracy"],
                    "sharpe_ratio": metrics["sharpe_ratio"],
                    "max_drawdown": metrics["max_drawdown"],
                    "profit_factor": metrics["profit_factor"],
                    "samples": metrics["samples"],
                    "combined_score": combined_score,
                })
        
        # Sort by combined score (descending)
        rankings.sort(key=lambda x: x["combined_score"], reverse=True)
        return rankings

    def save_state(self, path: str) -> None:
        state = {
            "n_outcomes": self.n_outcomes,
            "hits": list(self._hits),
            "calibrator": {"a": self.calibrator.a, "b": self.calibrator.b,
                           "data": list(self.calibrator.data)},
            "models": {m.name: {"losses": list(m._losses), "hits": list(m._hits)}
                       for m in self.models},
            "regime_history": list(self.regime_history),
            "current_regime": self.current_regime,
            "regime_changes": self.regime_changes,
            "enable_dynamic_weighting": self.enable_dynamic_weighting,
            "enable_regime_detection": self.enable_regime_detection,
        }
        with open(path + ".tmp", "w") as fh:
            json.dump(state, fh)
        try:
            os.replace(path + ".tmp", path)
        except OSError:
            # Bind-mounted single file: rename-over fails with EBUSY.
            with open(path, "w") as fh:
                fh.write(open(path + ".tmp").read())
            os.remove(path + ".tmp")
        # Persist learned model weights (river online learners) on the data
        # volume so they survive container rebuilds.
        try:
            from config import DATA_DIR
            mdir = DATA_DIR / "ml_models"
            mdir.mkdir(parents=True, exist_ok=True)
            for m in self.models:
                if hasattr(m, "save"):
                    m.save(str(mdir / f"{m.name}.pkl"))
        except Exception:
            log.exception("ensemble model weight save failed")

    def load_state(self, path: str) -> None:
        if not os.path.exists(path):
            return
        with open(path) as fh:
            state = json.load(fh)
        self.n_outcomes = state.get("n_outcomes", 0)
        self._hits.extend(state.get("hits", []))
        c = state.get("calibrator", {})
        self.calibrator.a = c.get("a", self.calibrator.a)
        self.calibrator.b = c.get("b", self.calibrator.b)
        self.calibrator.data.extend(tuple(r) for r in c.get("data", []))
        for m in self.models:
            saved = state.get("models", {}).get(m.name)
            if saved:
                m._losses.extend(saved["losses"])
                m._hits.extend(saved["hits"])
        
        try:
            from config import DATA_DIR
            mdir = DATA_DIR / "ml_models"
            for m in self.models:
                if hasattr(m, "load"):
                    m.load(str(mdir / f"{m.name}.pkl"))
        except Exception:
            log.exception("ensemble model weight load failed")

        # Load regime data if available
        if "regime_history" in state:
            self.regime_history.extend(state["regime_history"])
        if "current_regime" in state:
            self.current_regime = state["current_regime"]
        if "regime_changes" in state:
            self.regime_changes = state["regime_changes"]
        if "enable_dynamic_weighting" in state:
            self.enable_dynamic_weighting = state["enable_dynamic_weighting"]
        if "enable_regime_detection" in state:
            self.enable_regime_detection = state["enable_regime_detection"]