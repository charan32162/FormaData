"""Create owned dataset and processing metadata

Revision ID: 0001_b1
Revises:
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0001_b1'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('users',
        sa.Column('subject', sa.String(length=255), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("btrim(subject) <> ''", name=op.f('ck_users_subject_present')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
        sa.UniqueConstraint('subject', name=op.f('uq_users_subject'))
    )
    op.create_table('datasets',
        sa.Column('owner_id', sa.Uuid(), nullable=False),
        sa.Column('label', sa.String(length=255), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("btrim(label) <> ''", name=op.f('ck_datasets_label_present')),
        sa.CheckConstraint('expires_at > created_at', name=op.f('ck_datasets_retention')),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_datasets_owner_id'), ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_datasets')),
        sa.UniqueConstraint('id', 'owner_id', name=op.f('uq_datasets_id_owner_id'))
    )
    op.create_index(op.f('ix_datasets_expires_at'), 'datasets', ['expires_at'], unique=False)
    op.create_index(op.f('ix_datasets_owner_id_created_at'), 'datasets', ['owner_id', 'created_at'], unique=False)
    op.create_table('audit_events',
        sa.Column('dataset_id', sa.Uuid(), nullable=False),
        sa.Column('actor_id', sa.Uuid(), nullable=False),
        sa.Column('action', sa.String(length=64), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("action ~ '^[a-z][a-z0-9_.]{0,63}$'", name=op.f('ck_audit_events_action')),
        sa.ForeignKeyConstraint(['dataset_id', 'actor_id'], ['datasets.id', 'datasets.owner_id'], name=op.f('fk_audit_events_dataset_id'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_events'))
    )
    op.create_index(op.f('ix_audit_events_dataset_id_created_at'), 'audit_events', ['dataset_id', 'created_at'], unique=False)
    op.create_table('dataset_versions',
        sa.Column('dataset_id', sa.Uuid(), nullable=False),
        sa.Column('owner_id', sa.Uuid(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('source_sha256', sa.String(length=64), nullable=False),
        sa.Column('byte_count', sa.BigInteger(), nullable=False),
        sa.Column('row_count', sa.Integer(), nullable=False),
        sa.Column('column_count', sa.Integer(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("source_sha256 ~ '^[0-9a-f]{64}$'", name=op.f('ck_dataset_versions_digest')),
        sa.CheckConstraint('row_count > 0 AND column_count > 0 AND byte_count > 0', name=op.f('ck_dataset_versions_size')),
        sa.CheckConstraint('version > 0', name=op.f('ck_dataset_versions_version')),
        sa.ForeignKeyConstraint(['dataset_id', 'owner_id'], ['datasets.id', 'datasets.owner_id'], name=op.f('fk_dataset_versions_dataset_id'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_dataset_versions')),
        sa.UniqueConstraint('dataset_id', 'version', name=op.f('uq_dataset_versions_dataset_id_version')),
        sa.UniqueConstraint('id', 'owner_id', name=op.f('uq_dataset_versions_id_owner_id'))
    )
    op.create_table('mapping_versions',
        sa.Column('dataset_version_id', sa.Uuid(), nullable=False),
        sa.Column('owner_id', sa.Uuid(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('schema_version', sa.String(length=64), nullable=False),
        sa.Column('selections', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("jsonb_typeof(selections) = 'array' AND jsonb_array_length(selections) BETWEEN 1 AND 5 AND octet_length(selections::text) <= 32768", name=op.f('ck_mapping_versions_bounded_selections')),
        sa.CheckConstraint("version > 0 AND btrim(schema_version) <> ''", name=op.f('ck_mapping_versions_version')),
        sa.ForeignKeyConstraint(['dataset_version_id', 'owner_id'], ['dataset_versions.id', 'dataset_versions.owner_id'], name=op.f('fk_mapping_versions_dataset_version_id'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_mapping_versions')),
        sa.UniqueConstraint('dataset_version_id', 'version', name=op.f('uq_mapping_versions_dataset_version_id_version')),
        sa.UniqueConstraint('id', 'owner_id', name=op.f('uq_mapping_versions_id_owner_id'))
    )
    op.create_table('mapping_approvals',
        sa.Column('mapping_version_id', sa.Uuid(), nullable=False),
        sa.Column('approved_by', sa.Uuid(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['mapping_version_id', 'approved_by'], ['mapping_versions.id', 'mapping_versions.owner_id'], name=op.f('fk_mapping_approvals_mapping_version_id'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_mapping_approvals')),
        sa.UniqueConstraint('mapping_version_id', name=op.f('uq_mapping_approvals_mapping_version_id'))
    )
    op.create_table('processing_runs',
        sa.Column('approval_id', sa.Uuid(), nullable=False),
        sa.Column('rules_version', sa.String(length=64), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("(status = 'running' AND finished_at IS NULL) OR (status IN ('completed', 'failed') AND finished_at IS NOT NULL AND finished_at >= created_at)", name=op.f('ck_processing_runs_lifecycle')),
        sa.CheckConstraint("btrim(rules_version) <> ''", name=op.f('ck_processing_runs_rules_present')),
        sa.ForeignKeyConstraint(['approval_id'], ['mapping_approvals.id'], name=op.f('fk_processing_runs_approval_id'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_processing_runs'))
    )
    op.create_index(op.f('ix_processing_runs_approval_id_created_at'), 'processing_runs', ['approval_id', 'created_at'], unique=False)
    op.create_table('export_artifacts',
        sa.Column('run_id', sa.Uuid(), nullable=False),
        sa.Column('kind', sa.String(length=32), nullable=False),
        sa.Column('storage_key', sa.Uuid(), nullable=False),
        sa.Column('byte_count', sa.BigInteger(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("kind IN ('cleaned.csv', 'validation.json', 'quarantine.csv', 'quarantine.json')", name=op.f('ck_export_artifacts_kind')),
        sa.CheckConstraint('byte_count > 0 AND expires_at > created_at', name=op.f('ck_export_artifacts_size_retention')),
        sa.ForeignKeyConstraint(['run_id'], ['processing_runs.id'], name=op.f('fk_export_artifacts_run_id'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_export_artifacts')),
        sa.UniqueConstraint('run_id', 'kind', name=op.f('uq_export_artifacts_run_id_kind')),
        sa.UniqueConstraint('storage_key', name=op.f('uq_export_artifacts_storage_key'))
    )
    op.create_index(op.f('ix_export_artifacts_expires_at'), 'export_artifacts', ['expires_at'], unique=False)
    op.create_table('validation_summaries',
        sa.Column('run_id', sa.Uuid(), nullable=False),
        sa.Column('total_rows', sa.Integer(), nullable=False),
        sa.Column('accepted_rows', sa.Integer(), nullable=False),
        sa.Column('quarantined_rows', sa.Integer(), nullable=False),
        sa.Column('quarantine_count', sa.Integer(), nullable=False),
        sa.Column('quality_score', sa.Integer(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('quality_score BETWEEN 0 AND 100', name=op.f('ck_validation_summaries_quality')),
        sa.CheckConstraint('quarantine_count >= quarantined_rows AND (quarantined_rows > 0 OR quarantine_count = 0)', name=op.f('ck_validation_summaries_rejections')),
        sa.CheckConstraint('total_rows > 0 AND accepted_rows >= 0 AND quarantined_rows >= 0 AND total_rows = accepted_rows + quarantined_rows', name=op.f('ck_validation_summaries_accounting')),
        sa.ForeignKeyConstraint(['run_id'], ['processing_runs.id'], name=op.f('fk_validation_summaries_run_id'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_validation_summaries')),
        sa.UniqueConstraint('run_id', name=op.f('uq_validation_summaries_run_id'))
    )


def downgrade() -> None:
    op.drop_table('validation_summaries')
    op.drop_index(op.f('ix_export_artifacts_expires_at'), table_name='export_artifacts')
    op.drop_table('export_artifacts')
    op.drop_index(op.f('ix_processing_runs_approval_id_created_at'), table_name='processing_runs')
    op.drop_table('processing_runs')
    op.drop_table('mapping_approvals')
    op.drop_table('mapping_versions')
    op.drop_table('dataset_versions')
    op.drop_index(op.f('ix_audit_events_dataset_id_created_at'), table_name='audit_events')
    op.drop_table('audit_events')
    op.drop_index(op.f('ix_datasets_owner_id_created_at'), table_name='datasets')
    op.drop_index(op.f('ix_datasets_expires_at'), table_name='datasets')
    op.drop_table('datasets')
    op.drop_table('users')
