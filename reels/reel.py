from app import db

class Reel(db.Model):

    id=db.Column(
        db.Integer,
        primary_key=True
    )

    topic=db.Column(
        db.String(100),
        nullable=False
    )

    views=db.Column(
        db.Integer
    )

    likes=db.Column(
        db.Integer
    )

    comments=db.Column(
        db.Integer
    )

    shares=db.Column(
        db.Integer
    )

    score=db.Column(
        db.Float
    )

    viral=db.Column(
        db.Boolean
    )

    created_at=db.Column(
        db.DateTime,
        server_default=db.func.now()
    )