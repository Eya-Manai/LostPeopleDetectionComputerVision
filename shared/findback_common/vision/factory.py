from ..config import Settings


def create_embedder(cfg: Settings):
    if cfg.recognizer == "arcface":
        from .arcface import ArcFaceEmbedder
        return ArcFaceEmbedder(cfg.models_dir / cfg.arcface_model)
    if cfg.recognizer == "sface":
        from .embedder import FaceEmbedder
        return FaceEmbedder(cfg.models_dir / cfg.recognizer_model)
    raise ValueError(f"Unknown RECOGNIZER={cfg.recognizer!r} (use 'sface' or 'arcface')")