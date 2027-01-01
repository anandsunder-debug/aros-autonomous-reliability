"""Optional neural reliability primitives and synthetic pretraining data.

Importing :mod:`aros_mvp.neural` does not require PyTorch. The telemetry
encoder is an optional extra and lives in :mod:`aros_mvp.neural.telemetry_encoder`.
"""
from .corpus import FaultCorpusConfig, generate_fault_corpus, write_fault_corpus

__all__ = ["FaultCorpusConfig", "generate_fault_corpus", "write_fault_corpus"]
