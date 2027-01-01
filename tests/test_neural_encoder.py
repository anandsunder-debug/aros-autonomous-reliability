import pytest

torch = pytest.importorskip("torch")
from aros_mvp.neural.telemetry_encoder import NeuralTelemetryEncoder


def test_encoder_returns_finite_latent_tensor_with_expected_shape():
    model = NeuralTelemetryEncoder(feature_dim=6, hidden_dim=24, output_dim=12)
    x = torch.rand(2, 10, 5, 6)
    adjacency = torch.zeros(5, 5)
    adjacency[0, 1] = adjacency[1, 2] = adjacency[2, 3] = adjacency[3, 4] = 1
    mask = torch.ones_like(x, dtype=torch.bool)
    mask[:, 3, 2, 1] = False
    encoded = model(x, adjacency, mask)
    assert encoded.shape == (2, 10, 5, 12)
    assert torch.isfinite(encoded).all()


def test_encoder_supports_batch_specific_graphs():
    model = NeuralTelemetryEncoder(feature_dim=6, hidden_dim=16, output_dim=8)
    x = torch.rand(3, 7, 4, 6)
    adjacency = torch.rand(3, 4, 4)
    encoded = model(x, adjacency)
    assert encoded.shape == (3, 7, 4, 8)


def test_encoder_rejects_invalid_graph_and_mask():
    model = NeuralTelemetryEncoder(feature_dim=6, hidden_dim=16, output_dim=8)
    x = torch.rand(1, 4, 3, 6)
    with pytest.raises(ValueError, match="adjacency"):
        model(x, torch.zeros(4, 4))
    with pytest.raises(ValueError, match="observed_mask"):
        model(x, torch.zeros(3, 3), torch.ones(1, 4, 3, 1, dtype=torch.bool))
    bad = torch.zeros(3, 3)
    bad[0, 1] = -1
    with pytest.raises(ValueError, match="non-negative"):
        model(x, bad)


def test_encoder_accepts_integer_adjacency():
    model = NeuralTelemetryEncoder(feature_dim=6, hidden_dim=16, output_dim=8)
    x = torch.rand(1, 5, 4, 6)
    adjacency = torch.tensor([[0, 1, 0, 0], [0, 0, 1, 0],
                              [0, 0, 0, 1], [0, 0, 0, 0]], dtype=torch.int64)
    encoded = model(x, adjacency)
    assert encoded.shape == (1, 5, 4, 8)
    assert torch.isfinite(encoded).all()
