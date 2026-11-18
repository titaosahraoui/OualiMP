from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from oualimp.db import Base


class DocCounter(Base):
    """Last number issued per document series, plant and Algiers year."""

    __tablename__ = "doc_counter"
    __table_args__ = (CheckConstraint("last_value >= 0", name="doc_counter_last_value_positive"),)

    series: Mapped[str] = mapped_column(String(8), primary_key=True)
    plant_code: Mapped[str] = mapped_column(String(6), primary_key=True, server_default="")
    year: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    last_value: Mapped[int]
