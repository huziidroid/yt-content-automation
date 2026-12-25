from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base


class Setting(Base):
    __tablename__ = "settings"
    value = col(JSONB, nullable=False)
