"""account business profiles

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-18 20:38:31.226315

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add account.business_profiles."""
    op.create_table('business_profiles',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('business_name', sa.String(length=200), nullable=False),
    sa.Column('business_type', sa.Enum('goods', 'services', name='businesstype', native_enum=False, length=32), nullable=False),
    sa.Column('business_class', sa.Enum('sole_owner', 'limited', 'enterprise', 'group', name='businessclass', native_enum=False, length=32), nullable=False),
    sa.Column('registration_number', sa.String(length=100), nullable=True),
    sa.Column('registration_date', sa.Date(), nullable=False),
    sa.Column('tax_id', sa.String(length=100), nullable=True),
    sa.Column('email', sa.String(length=320), nullable=True),
    sa.Column('phone_number', sa.String(length=32), nullable=False),
    sa.Column('country', sa.String(length=2), nullable=False),
    sa.Column('state', sa.String(length=100), nullable=False),
    sa.Column('lga', sa.String(length=100), nullable=True),
    sa.Column('postcode', sa.String(length=20), nullable=True),
    sa.Column('address_line_1', sa.String(length=255), nullable=False),
    sa.Column('address_line_2', sa.String(length=255), nullable=True),
    sa.Column('status', sa.Enum('pending', 'approved', 'rejected', name='profilestatus', native_enum=False, length=32), server_default='pending', nullable=False),
    sa.Column('reviewed_by', sa.UUID(), nullable=True),
    sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('rejection_reason', sa.Text(), nullable=True),
    sa.Column('entry_date', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_updated_date', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['reviewed_by'], ['account.users.id'], name=op.f('fk_business_profiles_reviewed_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['account.users.id'], name=op.f('fk_business_profiles_user_id_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_business_profiles')),
    schema='account'
    )
    op.create_index(op.f('ix_account_business_profiles_status'), 'business_profiles', ['status'], unique=False, schema='account')
    op.create_index(op.f('ix_account_business_profiles_user_id'), 'business_profiles', ['user_id'], unique=False, schema='account')
    op.create_index('uq_business_profiles_registration_number', 'business_profiles', ['registration_number'], unique=True, schema='account', postgresql_where=sa.text("status <> 'rejected'"))


def downgrade() -> None:
    """Drop account.business_profiles."""
    op.drop_index('uq_business_profiles_registration_number', table_name='business_profiles', schema='account', postgresql_where=sa.text("status <> 'rejected'"))
    op.drop_index(op.f('ix_account_business_profiles_user_id'), table_name='business_profiles', schema='account')
    op.drop_index(op.f('ix_account_business_profiles_status'), table_name='business_profiles', schema='account')
    op.drop_table('business_profiles', schema='account')
