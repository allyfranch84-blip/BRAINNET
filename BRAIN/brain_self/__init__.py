"""
Brain Self Analyzer (BSA)

Sistema responsável pela autoconsciência estrutural da Brainnet.

Objetivos
---------
- Conhecer a própria estrutura.
- Indexar o projeto.
- Construir conhecimento estrutural.
- Detectar alterações.
- Fornecer uma API única para o restante da Brainnet.

Este módulo NÃO depende de:
    - LLM
    - Internet
    - APIs externas
"""

from pathlib import Path

from .brain_self_analyzer import BrainSelfAnalyzer

__all__ = [
    "BrainSelfAnalyzer",
    "create",
]

__version__ = "0.1.0"


def create(project_root=None) -> BrainSelfAnalyzer:
    """
    Cria uma instância do Brain Self Analyzer.

    Parameters
    ----------
    project_root:
        Diretório raiz da Brainnet.
        Caso None, utiliza o diretório atual.

    Returns
    -------
    BrainSelfAnalyzer
    """

    if project_root is None:
        project_root = Path.cwd()

    return BrainSelfAnalyzer(Path(project_root))