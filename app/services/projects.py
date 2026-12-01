from sqlalchemy import func, select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.exceptions import NotFoundError, AccessDeniedError
from app.models.applications import ApplicationsOrm
from app.models.projects import ProjectsOrm
from app.models.reviews import ReviewsOrm
from app.models.tasks import TasksOrm
from app.services.lookups import get_project_by_id, get_user_by_id
from app.schemas.projects import CreateProject, UpdateProject
from app.schemas.reviews import CreateReview


async def get_all_projects(session: AsyncSession) -> list[ProjectsOrm]:
    projects = await session.scalars(
        select(ProjectsOrm)
    )

    result = projects.all()
    if len(result) == 0:
        raise NotFoundError('Проекты не найдены!')
    return result


async def get_project_with_relations(session: AsyncSession, project_id: int) -> ProjectsOrm:
    project = await session.scalar(
        select(ProjectsOrm)
        .where(ProjectsOrm.id == project_id)
        .options(
            selectinload(ProjectsOrm.customer),
            selectinload(ProjectsOrm.developer),
            selectinload(ProjectsOrm.payment_status),
            selectinload(ProjectsOrm.project_task),
            selectinload(ProjectsOrm.developer_applications)
        )
    )

    if project is None:
        raise NotFoundError(f'Проекты не найдены!')
    return project


async def get_projects_by_keywords(session: AsyncSession, keywords: str, limit: int) -> list[ProjectsOrm]:
    query = await session.scalars(
        select(ProjectsOrm)
        .where(
            func.to_tsvector(
                'english',
                ProjectsOrm.skills
            ).bool_op("@@")(
                func.plainto_tsquery(
                    "english",
                    keywords
                )
            )
        )
        .limit(limit)
    )

    projects = query.all()
    if len(projects) == 0:
        raise NotFoundError('Проекты не найдены!')
    return projects


async def get_best_paid_projects(session: AsyncSession, limit: int) -> list[ProjectsOrm]:
    """
    Retrieve projects with the highest budgets.

    Sort projects by budget in descending order
    and limit the number of returned results.
    """
    projects = await session.scalars(
        select(ProjectsOrm)
        .order_by(ProjectsOrm.budget.desc())
        .limit(limit)
    )

    result = projects.all()
    if len(result) == 0:
        raise NotFoundError('Проекты не найдены!')
    return result


async def get_projects_by_applications(session: AsyncSession, limit: int) -> list[ProjectsOrm]:
    """
    Retrieve projects ranked by application count.

    Count the applications for each project and
    sort projects by application count in descending order.
    """
    projects = await session.execute(
        select(
            ProjectsOrm.id.label('project_id'),
            ProjectsOrm.title.label('project_title'),
            func.count(ApplicationsOrm.id).label('applications')
        )
        .outerjoin(ApplicationsOrm, ApplicationsOrm.project_id == ProjectsOrm.id)
        .group_by(ProjectsOrm.id)
        .order_by(func.count(ApplicationsOrm.id).desc())
        .limit(limit)
    )

    result = projects.mappings().all()
    if len(result) == 0:
        raise NotFoundError('Проекты не найдены!')
    return result


async def create_project(session: AsyncSession, project: CreateProject) -> ProjectsOrm:
    new_project = ProjectsOrm(
        title=project.title,
        description=project.description,
        budget=project.budget,
        customer_id=project.customer_id,
        project_task=[
            TasksOrm(
                task=task.task,
                description=task.description,
                priority=task.priority,
                deadline=task.deadline
            )
            for task in project.project_task
        ]
    )
    session.add(new_project)
    await session.commit()
    return await get_project_with_relations(session, new_project.id)


async def add_developer_in_project(session: AsyncSession, customer_id: int, developer_id: int, project_id: int):
    """
    Assign a developer to a project from its applications.

    Verify that the customer owns the project and
    that the selected developer has submitted an application.
    Assign the developer to the project.
    """
    project = await get_project_by_id(session, project_id)
    if project.customer_id != customer_id:
        raise AccessDeniedError()

    application = await session.scalar(
        select(ApplicationsOrm)
        .where(
            ApplicationsOrm.project_id == project_id,
            ApplicationsOrm.developer_id == developer_id
        )
    )
    if application is None:
        raise NotFoundError('Заявка не найдена!')

    project.developer_id = developer_id
    await session.commit()
    return {'msg': 'Разработчик добавлен!'}


async def add_mark(session: AsyncSession, review: CreateReview, project_id: int) -> dict:
    await get_project_by_id(session, project_id)

    new_mark = ReviewsOrm(
        project_id=project_id,
        reviewer_id=review.reviewer_id,
        reviewee_id=review.reviewee_id,
        rating=review.rating
    )
    session.add(new_mark)
    await session.flush()

    update_rating = await session.scalar(
        select(func.avg(ReviewsOrm.rating))
        .where(ReviewsOrm.reviewee_id == review.reviewee_id)
    )

    user = await get_user_by_id(session, review.reviewee_id)
    user.rating = update_rating

    await session.commit()
    return {'msg': f'Оценка пользователю {user.username} успешно выставлена!'}


async def update_project(session: AsyncSession, project_id: int, data: UpdateProject, user_id: int) -> ProjectsOrm:
    project = await get_project_with_relations(session, project_id)
    if project.customer_id != user_id:
        raise AccessDeniedError()

    changes = data.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(project, key, value)
    await session.commit()
    return await get_project_with_relations(session, project.id)


async def delete_project(session: AsyncSession, project_id: int, user_id: int) -> dict:
    project = await get_project_with_relations(session, project_id)
    if project.customer_id != user_id:
        raise AccessDeniedError()

    await session.delete(project)
    await session.commit()
    return {'msg': f'Проект {project.title} удален!'}