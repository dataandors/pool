"""initial schema: module schemas and tables

Revision ID: 0001
Revises:
Create Date: 2026-12-16 23:31:08.121448

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the account schema and its tables."""
    op.execute('CREATE SCHEMA IF NOT EXISTS "account"')
    op.create_table('businesses',
    sa.Column('business_type', sa.Enum('goods', 'services', name='businesstype', native_enum=False, length=32), nullable=False),
    sa.Column('status', sa.Enum('pending', 'active', 'suspended', 'closed', name='accountbusinessstatus', native_enum=False, length=32), server_default='pending', nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_businesses')),
    schema='account'
    )
    op.create_table('permissions',
    sa.Column('key', sa.String(length=150), nullable=False),
    sa.Column('parent_key', sa.String(length=150), nullable=True),
    sa.Column('kind', sa.Enum('group', 'action', name='permissionkind', native_enum=False, length=32), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('is_sensitive', sa.Boolean(), server_default='false', nullable=False),
    sa.ForeignKeyConstraint(['parent_key'], ['account.permissions.key'], name=op.f('fk_permissions_parent_key_permissions'), onupdate='CASCADE', ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('key', name=op.f('pk_permissions')),
    schema='account'
    )
    op.create_index(op.f('ix_account_permissions_parent_key'), 'permissions', ['parent_key'], unique=False, schema='account')
    op.create_table('roles',
    sa.Column('role_key', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('name', sa.Enum('buyer', 'seller_staff', 'seller_manager', 'seller_owner', 'finance', 'ad_admin', 'admin', 'super_admin', name='rolename', native_enum=False, length=32), nullable=False),
    sa.Column('scope_type', sa.Enum('buyer', 'business', 'platform', name='rolescope', native_enum=False, length=32), nullable=False),
    sa.Column('requires_mfa', sa.Boolean(), server_default='false', nullable=False),
    sa.PrimaryKeyConstraint('role_key', name=op.f('pk_roles')),
    sa.UniqueConstraint('name', name=op.f('uq_roles_name')),
    schema='account'
    )
    op.create_table('role_permissions',
    sa.Column('role_key', sa.UUID(), nullable=False),
    sa.Column('permission_key', sa.String(length=150), nullable=False),
    sa.Column('scope', sa.Enum('own', 'business', 'platform', name='permissionscope', native_enum=False, length=32), nullable=False),
    sa.Column('limits', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.ForeignKeyConstraint(['permission_key'], ['account.permissions.key'], name=op.f('fk_role_permissions_permission_key_permissions'), onupdate='CASCADE', ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['role_key'], ['account.roles.role_key'], name=op.f('fk_role_permissions_role_key_roles'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('role_key', 'permission_key', name=op.f('pk_role_permissions')),
    schema='account'
    )
    op.create_table('users',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=True),
    sa.Column('first_name', sa.String(length=100), nullable=True),
    sa.Column('last_name', sa.String(length=100), nullable=True),
    sa.Column('status', sa.Enum('active', 'suspended', 'locked', 'deactivated', name='userstatus', native_enum=False, length=32), server_default='active', nullable=False),
    sa.Column('registered_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['id'], ['auth.users.id'], name=op.f('fk_users_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    schema='account'
    )
    op.create_index(op.f('ix_account_users_email'), 'users', ['email'], unique=True, schema='account')
    op.create_table('buyer_contacts',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('phone_number', sa.String(length=32), nullable=False),
    sa.Column('country_code', sa.String(length=8), nullable=False),
    sa.Column('state', sa.String(length=100), nullable=False),
    sa.Column('lga', sa.String(length=100), nullable=True),
    sa.Column('postcode', sa.String(length=20), nullable=True),
    sa.Column('address_line_1', sa.String(length=255), nullable=False),
    sa.Column('address_line_2', sa.String(length=255), nullable=True),
    sa.Column('is_default', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['account.users.id'], name=op.f('fk_buyer_contacts_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_buyer_contacts')),
    schema='account'
    )
    op.create_index(op.f('ix_account_buyer_contacts_user_id'), 'buyer_contacts', ['user_id'], unique=False, schema='account')
    op.create_table('login_events',
    sa.Column('user_id', sa.UUID(), nullable=True),
    sa.Column('email', sa.String(length=320), nullable=True),
    sa.Column('success', sa.Boolean(), nullable=False),
    sa.Column('failure_reason', sa.Text(), nullable=True),
    sa.Column('ip_address', sa.String(length=45), nullable=True),
    sa.Column('user_agent', sa.Text(), nullable=True),
    sa.Column('notified_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['account.users.id'], name=op.f('fk_login_events_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_login_events')),
    schema='account'
    )
    op.create_index(op.f('ix_account_login_events_user_id'), 'login_events', ['user_id'], unique=False, schema='account')
    op.create_table('notifications',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('template_code', sa.String(length=100), nullable=True),
    sa.Column('channel', sa.Enum('in_app', 'email', 'sms', 'push', name='notificationchannel', native_enum=False, length=32), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['account.users.id'], name=op.f('fk_notifications_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_notifications')),
    schema='account'
    )
    op.create_index(op.f('ix_account_notifications_user_id'), 'notifications', ['user_id'], unique=False, schema='account')
    op.create_table('sessions',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('auth_session_id', sa.UUID(), nullable=True),
    sa.Column('ip_address', sa.String(length=45), nullable=True),
    sa.Column('user_agent', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['account.users.id'], name=op.f('fk_sessions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sessions')),
    sa.UniqueConstraint('auth_session_id', name=op.f('uq_sessions_auth_session_id')),
    schema='account'
    )
    op.create_index(op.f('ix_account_sessions_user_id'), 'sessions', ['user_id'], unique=False, schema='account')
    op.create_table('user_roles',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('role_key', sa.UUID(), nullable=False),
    sa.Column('granted_by', sa.UUID(), nullable=True),
    sa.Column('granted_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['granted_by'], ['account.users.id'], name=op.f('fk_user_roles_granted_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['role_key'], ['account.roles.role_key'], name=op.f('fk_user_roles_role_key_roles'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['user_id'], ['account.users.id'], name=op.f('fk_user_roles_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_user_roles')),
    sa.UniqueConstraint('user_id', 'role_key', name=op.f('uq_user_roles_user_id_role_key')),
    schema='account'
    )
    op.create_index(op.f('ix_account_user_roles_role_key'), 'user_roles', ['role_key'], unique=False, schema='account')
    op.create_index(op.f('ix_account_user_roles_user_id'), 'user_roles', ['user_id'], unique=False, schema='account')


def downgrade() -> None:
    """Not supported: this migration never drops tables."""
    raise NotImplementedError("0001 has no downgrade: it never drops tables.")
