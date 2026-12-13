from alembic import op
import sqlalchemy as sa


revision = '49b8b1724987'
down_revision = 'fccbb74ed5eb'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('posts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('post_type', sa.Enum('review', 'quote', 'discussion', name='post_type', native_enum=False, create_constraint=True), server_default='discussion', nullable=False))
        batch_op.add_column(sa.Column('rating', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('image', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('book_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_posts_book_id'), ['book_id'], unique=False)
        batch_op.create_foreign_key('fk_posts_book_id', 'books', ['book_id'], ['id'], ondelete='SET NULL')
        batch_op.create_check_constraint('ck_posts_rating_range', 'rating IS NULL OR (rating >= 1 AND rating <= 5)')
        batch_op.drop_constraint('post_category', type_='check')
        batch_op.drop_column('category')


def downgrade():
    with op.batch_alter_table('posts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('category', sa.VARCHAR(length=11), server_default='other', nullable=False))
        batch_op.create_check_constraint('post_category', "category IN ('news', 'publication', 'tech', 'other')")
        batch_op.drop_constraint('ck_posts_rating_range', type_='check')
        batch_op.drop_constraint('fk_posts_book_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_posts_book_id'))
        batch_op.drop_column('book_id')
        batch_op.drop_column('image')
        batch_op.drop_column('rating')
        batch_op.drop_constraint('post_type', type_='check')
        batch_op.drop_column('post_type')

