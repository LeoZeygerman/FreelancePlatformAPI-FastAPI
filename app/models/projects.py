from sqlalchemy import ForeignKey, Index, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing import TYPE_CHECKING
from app.models.base import Base

if TYPE_CHECKING:
    from app.models.applications import ApplicationsOrm
    from app.models.reviews import ReviewsOrm
    from app.models.tasks import TasksOrm
    from app.models.payments import PaymentsOrm
    from app.models.users import UsersOrm


class ProjectsOrm(Base):
    __tablename__ = 'projects'

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    description: Mapped[str]
    skills: Mapped[str | None] = mapped_column(default=None)
    budget: Mapped[int]
    customer_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    developer_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=True)
    status: Mapped[bool] = mapped_column(default=False)

    customer: Mapped['UsersOrm'] = relationship(
        foreign_keys = [customer_id],
        back_populates = 'customer_projects'
    )

    developer: Mapped['UsersOrm | None'] = relationship(
        foreign_keys=[developer_id],
        back_populates='developer_projects'
    )

    payment_status: Mapped['PaymentsOrm'] = relationship(
        cascade='all, delete-orphan',
        back_populates='project'
    )

    project_task: Mapped[list['TasksOrm']] = relationship(
        back_populates='project',
        cascade="all, delete-orphan"

    )

    developer_applications: Mapped[list['ApplicationsOrm']] = relationship(
        cascade='all, delete-orphan',
        back_populates='project'
    )

    project_reviews: Mapped[list['ReviewsOrm']] = relationship(
        cascade='all, delete-orphan',
        foreign_keys='ReviewsOrm.project_id',
        back_populates='reviewee_project'
    )

    __table_args__ = (
        Index(
            'project_skills_idx',
            func.to_tsvector(text("'english'"), skills),
            postgresql_using='gin'
        ),
    )