import pytest


@pytest.fixture(autouse=True)
def sem_espera(monkeypatch):
    """As novas tentativas de rede não esperam de verdade nos testes."""
    monkeypatch.setattr("radar_dp.fontes.rede.dormir", lambda s: None)
