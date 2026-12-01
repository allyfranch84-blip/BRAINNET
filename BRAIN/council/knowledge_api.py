# BRAIN/council/knowledge_api.py
from brain_self import create as create_bsa
import logging

logger = logging.getLogger("KnowledgeAPI")

class KnowledgeAPI:
    def __init__(self, project_root: str):
        self.bsa = None
        try:
            self.bsa = create_bsa(project_root)
            self.bsa.scan()
        except Exception as e:
            logger.error(f"Falha ao inicializar o BSA: {e}")

    def get_project_statistics(self) -> dict:
        if not self.bsa:
            return {"files": 0, "python": 0, "size": 0, "folders": 0}
        return self.bsa.statistics()

    def get_most_connected_modules(self, top: int = 5) -> list:
        if not self.bsa:
            return []
        try:
            self.bsa.build_graph()
            return self.bsa.most_connected_modules(top)
        except Exception as e:
            logger.error(f"Erro ao gerar grafo: {e}")
            return []