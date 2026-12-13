from alembic import op
import sqlalchemy as sa


revision = '5feef734063c'
down_revision = '8a50a8ba5f96'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('posts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('user_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key('fk_posts_user_id', 'users', ['user_id'], ['id'])
        batch_op.drop_column('author')


def downgrade():
    with op.batch_alter_table('posts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('author', sa.VARCHAR(length=20), server_default=sa.text("'Anonymous'"), nullable=False))
        batch_op.drop_constraint('fk_posts_user_id', type_='foreignkey')
        batch_op.drop_column('user_id')

