"""application role

The application connects as `oualimp_app`, which owns nothing: it can read and write rows
but cannot alter tables, disable triggers or truncate (ADR 0003).

Revision ID: 0006
Revises: 0005
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0006"
down_revision: Union[str, Sequence[str], None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Roles are cluster-wide (the test database shares the cluster), so create only if missing.
    op.execute("""
        do $$ begin
            if not exists (select 1 from pg_roles where rolname = 'oualimp_app') then
                create role oualimp_app nologin;
            end if;
        end $$;
    """)
    op.execute("grant usage on schema public to oualimp_app")
    op.execute("""
        do $$
        declare t record;
        begin
            for t in select tablename from pg_tables
                     where schemaname = 'public' and tablename <> 'alembic_version' loop
                execute format('grant select, insert, update, delete on public.%I to oualimp_app', t.tablename);
            end loop;
        end $$;
    """)
    op.execute("grant usage, select on all sequences in schema public to oualimp_app")
    # Tables created by later migrations are covered too.
    op.execute("""
        alter default privileges for role current_user in schema public
        grant select, insert, update, delete on tables to oualimp_app
    """)
    op.execute("""
        alter default privileges for role current_user in schema public
        grant usage, select on sequences to oualimp_app
    """)
    # Append-only tables: every migration that creates one must repeat this revoke.
    op.execute("revoke update, delete, truncate on audit_event from oualimp_app")


def downgrade() -> None:
    # The role is cluster-wide and may be in use elsewhere: revoke, never drop.
    op.execute("""
        alter default privileges for role current_user in schema public
        revoke usage, select on sequences from oualimp_app
    """)
    op.execute("""
        alter default privileges for role current_user in schema public
        revoke select, insert, update, delete on tables from oualimp_app
    """)
    op.execute("revoke all on all sequences in schema public from oualimp_app")
    op.execute("revoke all on all tables in schema public from oualimp_app")
    op.execute("revoke usage on schema public from oualimp_app")
