from app.db.session import engine
from app.db import models  # noqa: F401 – ensure models are registered


def create_all() -> None:
    models.Base.metadata.create_all(bind=engine)
