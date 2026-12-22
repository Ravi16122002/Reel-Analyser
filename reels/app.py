from datetime import datetime
from functools import wraps
import hmac
import os
from pathlib import Path
import re
import secrets
from urllib.parse import urlsplit

import pandas as pd
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "var" / "app-instance"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_PATH = DATA_DIR / "reelai.db"

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("REELAI_SECRET_KEY") or secrets.token_hex(32)
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{DATABASE_PATH.as_posix()}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

db = SQLAlchemy(app)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(30), nullable=False, unique=True)
    password_hash = db.Column(db.String(256), nullable=False)


class Reel(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True, index=True)
    topic = db.Column(db.String(100), nullable=False)
    caption = db.Column(db.Text, nullable=False, default="")
    hashtags = db.Column(db.Text, nullable=False, default="")
    views = db.Column(db.Integer, nullable=False, default=0)
    likes = db.Column(db.Integer, nullable=False, default=0)
    comments = db.Column(db.Integer, nullable=False, default=0)
    shares = db.Column(db.Integer, nullable=False, default=0)
    score = db.Column(db.Float, nullable=False, default=0)
    caption_score = db.Column(db.Integer, nullable=False, default=0)
    hashtag_score = db.Column(db.Integer, nullable=False, default=0)
    growth_score = db.Column(db.Integer, nullable=False, default=0)
    growth_level = db.Column(db.String(20), nullable=False, default="Low")
    viral = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def engagement_rate(self):
        return calculate_engagement(self.views, self.likes, self.comments, self.shares)


def calculate_engagement(views, likes, comments, shares):
    if not views:
        return 0
    return round(((likes + comments + shares) / views) * 100, 2)


def normalize_topic(topic):
    return " ".join(topic.strip().title().split())


def parse_positive_int(field_name):
    value = request.form.get(field_name, "").strip()
    try:
        number = int(value)
    except ValueError:
        raise ValueError(f"{field_name.title()} must be a whole number.")
    if number < 0:
        raise ValueError(f"{field_name.title()} cannot be negative.")
    return number


def split_hashtags(raw_hashtags):
    tags = []
    for item in re.split(r"[\s,]+", raw_hashtags.strip()):
        tag = item.strip().lower()
        if not tag:
            continue
        if not tag.startswith("#"):
            tag = f"#{tag}"
        if re.fullmatch(r"#[a-z0-9_]+", tag) and tag not in tags:
            tags.append(tag)
    return tags


def analyze_caption(caption):
    clean = " ".join(caption.strip().split())
    words = re.findall(r"[A-Za-z0-9']+", clean)
    lower = clean.lower()

    score = 0
    notes = []

    if 8 <= len(words) <= 35:
        score += 25
        notes.append("Caption length is focused and easy to scan.")
    elif len(words) < 8:
        notes.append("Caption is very short; add context or a sharper promise.")
    else:
        score += 10
        notes.append("Caption may be long; keep the strongest idea near the start.")

    hook_terms = ["how", "why", "mistake", "secret", "stop", "before", "after", "save", "watch", "learn"]
    if any(term in lower for term in hook_terms):
        score += 25
        notes.append("Caption has a clear hook or curiosity trigger.")
    else:
        notes.append("Add a stronger hook word like how, why, mistake, or save.")

    if "?" in clean:
        score += 15
        notes.append("Question format can encourage comments.")
    else:
        notes.append("Add a question to invite audience replies.")

    cta_terms = ["comment", "share", "save", "follow", "try", "send"]
    if any(term in lower for term in cta_terms):
        score += 20
        notes.append("Caption includes a useful call to action.")
    else:
        notes.append("Add one direct call to action, such as save this or comment your take.")

    if clean and clean[0].isupper():
        score += 5
    if len(clean) <= 180:
        score += 10

    return {"score": min(score, 100), "notes": notes, "word_count": len(words)}


def analyze_hashtags(raw_hashtags, topic):
    tags = split_hashtags(raw_hashtags)
    topic_key = topic.lower().replace(" ", "")
    score = 0
    notes = []

    if 5 <= len(tags) <= 12:
        score += 35
        notes.append("Hashtag count is balanced for discovery without looking spammy.")
    elif len(tags) == 0:
        notes.append("Add 5 to 12 targeted hashtags.")
    elif len(tags) < 5:
        score += 15
        notes.append("Add a few more niche hashtags.")
    else:
        score += 15
        notes.append("Too many hashtags can dilute focus; keep the best 5 to 12.")

    if any(topic_key in tag.replace("#", "") for tag in tags):
        score += 25
        notes.append("Hashtags include the main topic.")
    else:
        notes.append("Include at least one hashtag that names the content topic.")

    niche_tags = [tag for tag in tags if len(tag) >= 8]
    if len(niche_tags) >= 2:
        score += 20
        notes.append("Good mix of niche tags for targeted reach.")
    else:
        notes.append("Add more niche-specific tags, not only broad ones.")

    if len(tags) == len(set(tags)):
        score += 10
    if any(tag in {"#reels", "#instagramreels", "#viral", "#trending"} for tag in tags):
        score += 10

    return {"score": min(score, 100), "notes": notes, "tags": tags}


def reels_dataframe(reels):
    return pd.DataFrame(
        [
            {
                "id": reel.id,
                "topic": reel.topic,
                "views": reel.views,
                "likes": reel.likes,
                "comments": reel.comments,
                "shares": reel.shares,
                "score": reel.score,
                "caption_score": reel.caption_score or 0,
                "hashtag_score": reel.hashtag_score or 0,
                "growth_score": reel.growth_score or 0,
                "growth_level": reel.growth_level or "Low",
                "viral": bool(reel.viral),
                "created_at": reel.created_at,
            }
            for reel in reels
        ]
    )


def topic_performance(df):
    if df.empty:
        return []

    grouped = (
        df.groupby("topic")
        .agg(
            avg_views=("views", "mean"),
            avg_score=("score", "mean"),
            reels=("id", "count"),
            total_views=("views", "sum"),
        )
        .sort_values("avg_views", ascending=False)
        .reset_index()
    )

    max_views = max(grouped["avg_views"].max(), 1)
    return [
        {
            "topic": row.topic,
            "avg_views": int(row.avg_views),
            "avg_score": round(row.avg_score, 2),
            "reels": int(row.reels),
            "total_views": int(row.total_views),
            "bar": round((row.avg_views / max_views) * 100, 1),
        }
        for row in grouped.itertuples()
    ]


def trend_over_time(df):
    if df.empty:
        return []

    clean = df.copy()
    clean["created_at"] = pd.to_datetime(clean["created_at"], errors="coerce")
    clean = clean.dropna(subset=["created_at"]).sort_values(["created_at", "id"])
    if clean.empty:
        return []

    clean["period"] = clean["created_at"].dt.strftime("%d %b")
    grouped = (
        clean.groupby("period", sort=False)
        .agg(views=("views", "sum"), engagement=("score", "mean"), reels=("id", "count"))
        .tail(7)
        .reset_index()
    )

    if len(grouped) > 1:
        max_views = max(grouped["views"].max(), 1)
        return [
            {
                "period": row.period,
                "views": int(row.views),
                "engagement": round(row.engagement, 2),
                "reels": int(row.reels),
                "bar": round((float(row.views) / float(max_views)) * 100, 1),
            }
            for row in grouped.itertuples()
        ]

    recent = clean.tail(8).copy()
    max_views = max(recent["views"].max(), 1)
    return [
        {
            "period": f"#{int(row.id)} {row.topic}",
            "views": int(row.views),
            "engagement": round(row.score, 2),
            "reels": 1,
            "bar": round((float(row.views) / float(max_views)) * 100, 1),
        }
        for row in recent.itertuples()
    ]


def growth_prediction(topic, views, likes, comments, shares, caption_score, hashtag_score, existing_reels):
    engagement = calculate_engagement(views, likes, comments, shares)
    df = reels_dataframe(existing_reels)

    if df.empty:
        avg_views = max(views, 1)
        avg_engagement = engagement
        topic_avg_views = views
    else:
        avg_views = max(df["views"].mean(), 1)
        avg_engagement = df["score"].mean()
        topic_rows = df[df["topic"] == topic]
        topic_avg_views = topic_rows["views"].mean() if not topic_rows.empty else avg_views

    score = 0
    reasons = []

    if views >= avg_views:
        score += 25
        reasons.append("Views are above your current average.")
    else:
        reasons.append("Views are still below your current average.")

    if engagement >= avg_engagement:
        score += 25
        reasons.append("Engagement is stronger than your usual baseline.")
    else:
        reasons.append("Engagement needs improvement against your baseline.")

    if topic_avg_views >= avg_views:
        score += 15
        reasons.append(f"{topic} is a proven topic in your history.")
    else:
        reasons.append(f"{topic} is not yet a proven top topic.")

    if shares >= max(1, int(views * 0.01)):
        score += 15
        reasons.append("Share rate is healthy, which supports growth.")
    else:
        reasons.append("Share rate is low; make the idea more saveable or relatable.")

    score += round(caption_score * 0.1)
    score += round(hashtag_score * 0.1)
    score = min(score, 100)

    if score >= 75:
        level = "High"
    elif score >= 45:
        level = "Medium"
    else:
        level = "Low"

    return {"score": score, "level": level, "reasons": reasons, "viral": score >= 65}


def ideas_for(topic):
    library = {
        "Comedy": ["Relatable office moment", "Expectation vs reality", "Fast POV skit"],
        "Education": ["One-minute breakdown", "Before and after lesson", "Mistakes to avoid"],
        "Motivation": ["Daily discipline story", "Small win challenge", "Creator routine"],
        "Fitness": ["Form correction reel", "Quick routine", "Progress comparison"],
        "Food": ["Budget recipe", "Street-style remake", "Three ingredient snack"],
    }
    return library.get(topic, ["Strong hook story", "Trend with your niche", "Problem-solution reel"])


def improvement_notes(views, likes, comments, shares):
    notes = []
    if views == 0:
        return ["Start by testing a clear hook and a simple call to action."]
    if likes / views < 0.08:
        notes.append("Sharpen the first three seconds so more viewers react.")
    if comments / views < 0.015:
        notes.append("Ask a specific question to pull more comments.")
    if shares / views < 0.008:
        notes.append("Make the takeaway more useful or relatable so people share it.")
    if not notes:
        notes.append("This reel is performing well. Build a follow-up around the same angle.")
    return notes


def build_dashboard_context(user_id):
    reels = Reel.query.filter_by(user_id=user_id).order_by(Reel.id.desc()).all()
    df = reels_dataframe(reels)

    if df.empty:
        return {
            "total_reels": 0,
            "avg_views": 0,
            "total_views": 0,
            "avg_engagement": 0,
            "best_topic": "No data yet",
            "viral_count": 0,
            "avg_growth": 0,
            "recent_reels": [],
            "topics": [],
            "trend": [],
        }

    topics = topic_performance(df)
    return {
        "total_reels": len(df),
        "avg_views": int(df["views"].mean()),
        "total_views": int(df["views"].sum()),
        "avg_engagement": round(df["score"].mean(), 2),
        "best_topic": topics[0]["topic"] if topics else "No data yet",
        "viral_count": int(df[df["viral"] == True].shape[0]),
        "avg_growth": int(df["growth_score"].mean()),
        "recent_reels": reels[:5],
        "topics": topics[:6],
        "trend": trend_over_time(df),
    }


def ensure_schema():
    db.create_all()
    columns = {column["name"] for column in inspect(db.engine).get_columns("reel")}
    migrations = {
        "user_id": "ALTER TABLE reel ADD COLUMN user_id INTEGER REFERENCES user(id)",
        "created_at": "ALTER TABLE reel ADD COLUMN created_at DATETIME",
        "caption": "ALTER TABLE reel ADD COLUMN caption TEXT NOT NULL DEFAULT ''",
        "hashtags": "ALTER TABLE reel ADD COLUMN hashtags TEXT NOT NULL DEFAULT ''",
        "caption_score": "ALTER TABLE reel ADD COLUMN caption_score INTEGER NOT NULL DEFAULT 0",
        "hashtag_score": "ALTER TABLE reel ADD COLUMN hashtag_score INTEGER NOT NULL DEFAULT 0",
        "growth_score": "ALTER TABLE reel ADD COLUMN growth_score INTEGER NOT NULL DEFAULT 0",
        "growth_level": "ALTER TABLE reel ADD COLUMN growth_level VARCHAR(20) NOT NULL DEFAULT 'Low'",
    }
    for column, statement in migrations.items():
        if column not in columns:
            db.session.execute(text(statement))
    db.session.execute(text("CREATE INDEX IF NOT EXISTS ix_reel_user_id ON reel (user_id)"))
    if "created_at" not in columns:
        db.session.execute(text("UPDATE reel SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL"))
    db.session.commit()


with app.app_context():
    ensure_schema()


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped_view


def valid_password(password):
    return (
        10 <= len(password) <= 128
        and any("A" <= character <= "Z" for character in password)
        and any("a" <= character <= "z" for character in password)
        and any(character.isdigit() for character in password)
        and any(not character.isalnum() for character in password)
    )


def safe_next_url(candidate):
    if not candidate or "\\" in candidate:
        return None
    parsed = urlsplit(candidate)
    allowed_paths = {
        url_for("dashboard"),
        url_for("analyze"),
        url_for("history"),
        url_for("insights"),
    }
    if not parsed.scheme and not parsed.netloc and parsed.path in allowed_paths and not parsed.query and not parsed.fragment:
        return parsed.path
    return None


@app.before_request
def load_user_and_check_csrf():
    user_id = session.get("user_id")
    g.user = db.session.get(User, user_id) if user_id is not None else None
    if user_id is not None and g.user is None:
        session.clear()

    if request.method == "POST":
        submitted_token = request.form.get("csrf_token", "")
        expected_token = session.get("csrf_token", "")
        if not expected_token or not submitted_token or not hmac.compare_digest(submitted_token, expected_token):
            abort(400)


@app.context_processor
def inject_template_context():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return {"current_user": g.get("user"), "csrf_token": session["csrf_token"]}


@app.route("/")
def dashboard():
    if g.user is None:
        return render_template("home.html")
    return redirect(url_for("dashboard_page"))


@app.route("/dashboard")
@login_required
def dashboard_page():
    return render_template("dashboard.html", **build_dashboard_context(g.user.id))


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(url_for("dashboard_page"))

    if request.method == "POST":
        user_id = request.form.get("user_id", "").strip().lower()
        password = request.form.get("password", "")
        if not re.fullmatch(r"[a-z0-9._-]{3,30}", user_id):
            flash("User ID must be 3–30 characters using letters, numbers, dots, underscores, or hyphens.", "error")
        elif not valid_password(password):
            flash("Password must be at least 10 characters and include an uppercase letter, lowercase letter, number, and symbol.", "error")
        else:
            user = User(user_id=user_id, password_hash=generate_password_hash(password))
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("That user ID is already taken. Choose another.", "error")
            else:
                session.clear()
                session["user_id"] = user.id
                flash("Your account is ready.", "success")
                return redirect(url_for("dashboard_page"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("dashboard_page"))

    next_url = safe_next_url(request.args.get("next") or request.form.get("next", ""))
    if request.method == "POST":
        user_id = request.form.get("user_id", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(user_id=user_id).first()
        if user is None or not check_password_hash(user.password_hash, password):
            flash("Invalid user ID or password.", "error")
        else:
            session.clear()
            session["user_id"] = user.id
            flash("Welcome back.", "success")
            return redirect(next_url or url_for("dashboard_page"))

    return render_template("login.html", next_url=next_url)


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("dashboard"))


@app.route("/analyze", methods=["GET", "POST"])
@login_required
def analyze():
    result = None

    if request.method == "POST":
        try:
            topic = normalize_topic(request.form.get("topic", ""))
            if not topic:
                raise ValueError("Topic is required.")
            caption = " ".join(request.form.get("caption", "").strip().split())
            raw_hashtags = request.form.get("hashtags", "").strip()
            views = parse_positive_int("views")
            likes = parse_positive_int("likes")
            comments = parse_positive_int("comments")
            shares = parse_positive_int("shares")
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("analyze"))

        engagement_score = calculate_engagement(views, likes, comments, shares)
        caption_report = analyze_caption(caption)
        hashtag_report = analyze_hashtags(raw_hashtags, topic)
        existing_reels = Reel.query.filter_by(user_id=g.user.id).all()
        growth = growth_prediction(
            topic,
            views,
            likes,
            comments,
            shares,
            caption_report["score"],
            hashtag_report["score"],
            existing_reels,
        )

        new_reel = Reel(
            user_id=g.user.id,
            topic=topic,
            caption=caption,
            hashtags=" ".join(hashtag_report["tags"]),
            views=views,
            likes=likes,
            comments=comments,
            shares=shares,
            score=engagement_score,
            caption_score=caption_report["score"],
            hashtag_score=hashtag_report["score"],
            growth_score=growth["score"],
            growth_level=growth["level"],
            viral=growth["viral"],
        )
        db.session.add(new_reel)
        db.session.commit()

        topics = topic_performance(reels_dataframe(Reel.query.filter_by(user_id=g.user.id).all()))
        best_topic = topics[0]["topic"] if topics else topic

        result = {
            "score": engagement_score,
            "viral": growth["viral"],
            "confidence": growth["score"],
            "growth": growth["level"],
            "growth_reasons": growth["reasons"],
            "caption": caption_report,
            "hashtags": hashtag_report,
            "ideas": ideas_for(topic),
            "recommendation": best_topic,
            "improvements": improvement_notes(views, likes, comments, shares),
            "topics": topics[:5],
        }

    return render_template("analyze.html", result=result)


@app.route("/history")
@login_required
def history():
    reels = Reel.query.filter_by(user_id=g.user.id).order_by(Reel.id.desc()).all()
    return render_template("history.html", reels=reels)


@app.route("/insights")
@login_required
def insights():
    reels = Reel.query.filter_by(user_id=g.user.id).order_by(Reel.id.desc()).all()
    df = reels_dataframe(reels)

    if df.empty:
        return render_template("insights.html", data=None)

    topics = topic_performance(df)
    best_topic = topics[0]["topic"]
    worst_topic = topics[-1]["topic"]
    avg_engagement = round(df["score"].mean(), 2)
    viral_count = int(df[df["viral"] == True].shape[0])
    avg_caption = int(df["caption_score"].mean())
    avg_hashtag = int(df["hashtag_score"].mean())
    avg_growth = int(df["growth_score"].mean())

    recommendations = []
    if avg_engagement < 8:
        recommendations.append("Increase viewer interaction with clearer questions and save-worthy tips.")
    if avg_caption < 60:
        recommendations.append("Improve captions with a clearer hook, question, and call to action.")
    if avg_hashtag < 60:
        recommendations.append("Use 5 to 12 targeted hashtags with at least two niche tags.")
    if viral_count < max(2, len(df) * 0.2):
        recommendations.append("Test more trend-led formats, but keep the topic tied to your niche.")
    recommendations.append(f"Double down on {best_topic}; it is your strongest topic by average views.")
    recommendations.append(f"Rework {worst_topic} with a better hook before posting more in that lane.")

    data = {
        "best": best_topic,
        "worst": worst_topic,
        "viral": viral_count,
        "engagement": avg_engagement,
        "caption_score": avg_caption,
        "hashtag_score": avg_hashtag,
        "growth_score": avg_growth,
        "topics": topics,
        "trend": trend_over_time(df),
        "recommendations": recommendations,
    }
    return render_template("insights.html", data=data)


@app.template_filter("number")
def number_filter(value):
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return value


@app.template_filter("date")
def date_filter(value):
    if not value:
        return "-"
    if isinstance(value, str):
        return value.split(" ")[0]
    return value.strftime("%d %b %Y")


if __name__ == "__main__":
    app.run(debug=True, use_reloader=False)


