from alembic import op
import sqlalchemy as sa


revision = 'a4e41eaf4f7a'
down_revision = '4368502bbd1b'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('role', sa.Enum('user', 'admin', name='user_role', native_enum=False, create_constraint=True), server_default='user', nullable=False))


def downgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('role')

