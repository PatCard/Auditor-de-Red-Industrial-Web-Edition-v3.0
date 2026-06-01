"""Projects CRUD API."""

import ipaddress
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.project import Project
from app.models.discovery import Target
from app.schemas.project import (
    ProjectCreate,
    ProjectUpdate,
    ProjectResponse,
    ProjectListResponse,
    TargetCreate,
)
from app.schemas.discovery import TargetResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.get("", response_model=ProjectListResponse)
async def list_projects(db: AsyncSession = Depends(get_db)):
    """List all audit projects ordered by creation date."""
    result = await db.execute(
        select(Project).order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()

    return ProjectListResponse(
        projects=[ProjectResponse.model_validate(p) for p in projects],
        total=len(projects),
    )


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(data: ProjectCreate, db: AsyncSession = Depends(get_db)):
    """Create a new audit project."""
    # Validate CIDR subnets
    for subnet in data.target_subnets:
        try:
            ipaddress.ip_network(subnet, strict=False)
        except ValueError:
            raise HTTPException(
                status_code=400, detail=f"Invalid CIDR subnet: {subnet}"
            )

    project = Project(
        name=data.name,
        description=data.description,
        target_subnets=data.target_subnets,
        gateway=data.gateway,
        interface=data.interface,
        config=data.config,
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)

    # If subnets were specified, expand them into targets
    if data.target_subnets:
        await _expand_targets(db, project.id, data.target_subnets)
        await db.commit()

    return ProjectResponse.model_validate(project)


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(project_id: str, db: AsyncSession = Depends(get_db)):
    """Get a single project by ID."""
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectResponse.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: str, data: ProjectUpdate, db: AsyncSession = Depends(get_db)
):
    """Update project fields."""
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    update_data = data.model_dump(exclude_unset=True)

    # Handle subnets update
    new_subnets = update_data.pop("target_subnets", None)
    if new_subnets is not None:
        for subnet in new_subnets:
            try:
                ipaddress.ip_network(subnet, strict=False)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid CIDR subnet: {subnet}")
        update_data["target_subnets"] = new_subnets

        # Build set of all IPs in the new subnets
        valid_ips: set[str] = set()
        for subnet in new_subnets:
            try:
                net = ipaddress.ip_network(subnet, strict=False)
                for host in net.hosts():
                    valid_ips.add(str(host))
            except ValueError:
                pass

        # Delete targets that are no longer in any configured subnet
        if valid_ips:
            from sqlalchemy import delete as sa_delete
            await db.execute(
                sa_delete(Target).where(
                    Target.project_id == project_id,
                    Target.ip_address.notin_(valid_ips),
                )
            )

        # Add new targets for IPs not yet in DB
        await _expand_targets(db, project_id, new_subnets)

    for key, value in update_data.items():
        setattr(project, key, value)

    await db.commit()
    await db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project_id: str, db: AsyncSession = Depends(get_db)):
    """Delete a project and all associated data."""
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await db.delete(project)
    await db.commit()


# --- Target management within a project ---

@router.get("/{project_id}/targets", response_model=List[TargetResponse])
async def list_targets(project_id: str, db: AsyncSession = Depends(get_db)):
    """List targets for a project."""
    # Verify project exists
    result = await db.execute(select(Project).where(Project.id == project_id))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Project not found")

    result = await db.execute(
        select(Target)
        .options(selectinload(Target.ports))
        .where(Target.project_id == project_id)
        .order_by(Target.ip_address)
    )
    targets = result.unique().scalars().all()
    return [TargetResponse.model_validate(t) for t in targets]


@router.post("/{project_id}/targets", response_model=List[TargetResponse], status_code=201)
async def add_targets(
    project_id: str, data: TargetCreate, db: AsyncSession = Depends(get_db)
):
    """Add targets to a project. Accepts IPs or CIDR ranges."""
    result = await db.execute(select(Project).where(Project.id == project_id))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Project not found")

    new_targets = await _expand_targets(db, project_id, data.ip_addresses)
    await db.commit()
    return [TargetResponse.model_validate(t) for t in new_targets]


@router.delete("/{project_id}/targets/{target_id}", status_code=204)
async def delete_target(
    project_id: str, target_id: int, db: AsyncSession = Depends(get_db)
):
    """Delete a specific target."""
    result = await db.execute(
        select(Target).where(Target.id == target_id, Target.project_id == project_id)
    )
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    await db.delete(target)
    await db.commit()


# --- Helpers ---

async def _expand_targets(
    db: AsyncSession, project_id: str, subnets: List[str]
) -> List[Target]:
    """Expand CIDR subnets into individual Target rows, skipping duplicates."""
    # Get existing IPs for this project
    result = await db.execute(
        select(Target.ip_address).where(Target.project_id == project_id)
    )
    existing_ips = {row[0] for row in result.all()}

    new_targets = []
    for subnet in subnets:
        try:
            net = ipaddress.ip_network(subnet, strict=False)
            for host in net.hosts():
                ip_str = str(host)
                if ip_str not in existing_ips:
                    target = Target(
                        project_id=project_id,
                        ip_address=ip_str,
                        status="pending",
                    )
                    db.add(target)
                    new_targets.append(target)
                    existing_ips.add(ip_str)  # Track locally to avoid duplicates within the same batch
        except ValueError:
            logger.warning(f"Skipping invalid subnet: {subnet}")
    await db.flush()
    return new_targets
