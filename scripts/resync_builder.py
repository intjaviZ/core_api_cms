import argparse
import asyncio
from dataclasses import dataclass, field
import sys

from app.core.config import load_settings
from app.core.database import db_manager
from app.integrations.builder.http_site_builder import HttpSiteBuilder
from app.integrations.builder.snapshot import build_publication_snapshot
from app.repositories.category_repository import PgCategoryRepository
from app.repositories.interfaces import ICategoryRepository, IPublicationRepository
from app.repositories.publication_repository import PgPublicationRepository
from app.services.ports.site_builder import (
    BuilderRejectedError,
    BuilderUnavailableError,
    SiteBuilder,
)


@dataclass
class ResyncSummary:
    ok: int = 0
    failed: list[tuple[int, str, str]] = field(default_factory=list)


async def resync_publications(
    pub_repo: IPublicationRepository,
    category_repo: ICategoryRepository,
    site_builder: SiteBuilder,
    dry_run: bool = False,
) -> ResyncSummary:
    summary = ResyncSummary()
    publications = await pub_repo.get_all_ordered_by_id()

    for pub in publications:
        pub_id = pub["publication_id"]
        slug = pub["slug"]
        status = pub["status"]

        try:
            if status == "PUBLISHED":
                category = await category_repo.get_by_id(pub["category_id"])
                if not category:
                    raise ValueError(f"Categoría {pub['category_id']} no encontrada")

                snapshot = build_publication_snapshot(
                    pub, category, pub.get("published_by_name")
                )
                if dry_run:
                    print(f"[DRY-RUN] PUT /api/v1/pages/{slug} (publication_id={pub_id})")
                    summary.ok += 1
                    continue

                built = await site_builder.publish_page(snapshot)
                if built.public_url != pub["public_url"]:
                    await pub_repo.update_public_url(pub_id, built.public_url)
                    print(
                        f"[OK] PUBLISHED publication_id={pub_id} slug={slug} "
                        f"(public_url actualizada -> {built.public_url})"
                    )
                else:
                    print(f"[OK] PUBLISHED publication_id={pub_id} slug={slug}")
                summary.ok += 1

            elif status == "ARCHIVED":
                if dry_run:
                    print(f"[DRY-RUN] DELETE /api/v1/pages/{slug} (publication_id={pub_id})")
                    summary.ok += 1
                    continue

                await site_builder.delete_page(slug)
                print(f"[OK] ARCHIVED publication_id={pub_id} slug={slug}")
                summary.ok += 1

            else:
                raise ValueError(f"Estado desconocido: {status}")

        except BuilderRejectedError as exc:
            reason = f"Rechazado por Builder: {exc.message} {exc.details}"
            print(f"[ERROR] publication_id={pub_id} slug={slug}: {reason}")
            summary.failed.append((pub_id, slug, reason))
        except BuilderUnavailableError as exc:
            reason = f"Builder no disponible: {exc.message}"
            print(f"[ERROR] publication_id={pub_id} slug={slug}: {reason}")
            summary.failed.append((pub_id, slug, reason))
        except Exception as exc:
            reason = f"{exc.__class__.__name__}: {exc}"
            print(f"[ERROR] publication_id={pub_id} slug={slug}: {reason}")
            summary.failed.append((pub_id, slug, reason))

    return summary


async def run_cli(dry_run: bool) -> int:
    settings = load_settings()
    builder = HttpSiteBuilder(
        base_url=settings.builder_base_url,
        timeout_seconds=settings.builder_timeout_seconds,
    )
    await db_manager.connect()
    try:
        async with db_manager.pool.acquire() as conn:
            pub_repo = PgPublicationRepository(conn)
            cat_repo = PgCategoryRepository(conn)
            summary = await resync_publications(
                pub_repo=pub_repo,
                category_repo=cat_repo,
                site_builder=builder,
                dry_run=dry_run,
            )
    finally:
        await builder.close()
        await db_manager.disconnect()

    print("\n--- Resumen de resincronización ---")
    print(f"Correctas: {summary.ok}")
    print(f"Fallidas:  {len(summary.failed)}")
    for pub_id, slug, reason in summary.failed:
        print(f"  - publication_id={pub_id} ({slug}): {reason}")

    return 0 if not summary.failed else 1


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Resincroniza las publicaciones del CMS Core con el servicio builder-sites."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Solo imprime lo que haría sin llamar al Builder ni modificar la base de datos.",
    )
    args = parser.parse_args()
    exit_code = asyncio.run(run_cli(dry_run=args.dry_run))
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
