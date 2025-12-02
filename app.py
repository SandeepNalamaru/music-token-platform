import os
from flask import Flask, render_template, redirect, url_for, flash, request
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

# Initialize Flask app
app = Flask(__name__)

# Configuration
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///music_platform.db')

# Fix for Render's postgres:// URL
if app.config['SQLALCHEMY_DATABASE_URI'].startswith('postgres://'):
    app.config['SQLALCHEMY_DATABASE_URI'] = app.config['SQLALCHEMY_DATABASE_URI'].replace('postgres://', 'postgresql://', 1)

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize extensions
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# ==================== MODELS ====================

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200))
    is_artist = db.Column(db.Boolean, default=False)
    balance = db.Column(db.Float, default=5.0)  # $5 signup bonus
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    artist_profile = db.relationship('Artist', backref='user', uselist=False)
    investments = db.relationship('Investment', backref='investor')

class Artist(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True)
    artist_name = db.Column(db.String(100), nullable=False)
    bio = db.Column(db.Text)
    spotify_url = db.Column(db.String(200))
    monthly_listeners = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    songs = db.relationship('Song', backref='artist')

class Song(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    artist_id = db.Column(db.Integer, db.ForeignKey('artist.id'))
    title = db.Column(db.String(200), nullable=False)
    release_date = db.Column(db.DateTime)
    spotify_url = db.Column(db.String(200))
    
    # Tokenization details
    token_symbol = db.Column(db.String(10))
    total_tokens = db.Column(db.Integer, default=1000)
    available_tokens = db.Column(db.Integer, default=1000)
    token_price = db.Column(db.Float, default=1.0)
    funding_goal = db.Column(db.Float, default=100.0)
    raised_amount = db.Column(db.Float, default=0.0)
    
    # Royalty info
    monthly_streams = db.Column(db.Integer, default=0)
    projected_monthly_royalty = db.Column(db.Float, default=0.0)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    investments = db.relationship('Investment', backref='song')
    perks = db.relationship('Perk', backref='song')

class Investment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    song_id = db.Column(db.Integer, db.ForeignKey('song.id'))
    tokens_owned = db.Column(db.Integer, default=0)
    investment_amount = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Perk(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    song_id = db.Column(db.Integer, db.ForeignKey('song.id'))
    tier = db.Column(db.String(50))  # 'basic', 'vip', 'premium'
    min_tokens = db.Column(db.Integer)
    description = db.Column(db.Text)
    
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ==================== ROUTES ====================

@app.route('/')
def index():
    featured_songs = Song.query.limit(6).all()
    return render_template('index.html', songs=featured_songs)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        is_artist = request.form.get('is_artist') == 'on'
        
        # Check if user exists
        if User.query.filter_by(email=email).first():
            flash('Email already registered', 'danger')
            return redirect(url_for('register'))
        
        # Create new user
        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
            is_artist=is_artist
        )
        db.session.add(user)
        db.session.commit()
        
        # If artist, create artist profile
        if is_artist:
            artist = Artist(
                user_id=user.id,
                artist_name=username
            )
            db.session.add(artist)
            db.session.commit()
        
        flash('Registration successful! You got $5 bonus to invest!', 'success')
        login_user(user)
        return redirect(url_for('dashboard'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.is_artist:
        artist = Artist.query.filter_by(user_id=current_user.id).first()
        songs = Song.query.filter_by(artist_id=artist.id).all() if artist else []
        return render_template('artist_dashboard.html', artist=artist, songs=songs)
    else:
        investments = Investment.query.filter_by(user_id=current_user.id).all()
        return render_template('investor_dashboard.html', investments=investments)

@app.route('/marketplace')
def marketplace():
    songs = Song.query.all()
    return render_template('marketplace.html', songs=songs)

@app.route('/song/<int:song_id>')
def song_detail(song_id):
    song = Song.query.get_or_404(song_id)
    perks = Perk.query.filter_by(song_id=song_id).all()
    return render_template('song_detail.html', song=song, perks=perks)

@app.route('/invest/<int:song_id>', methods=['POST'])
@login_required
def invest(song_id):
    song = Song.query.get_or_404(song_id)
    tokens = int(request.form.get('tokens', 1))
    cost = tokens * song.token_price
    
    if current_user.balance < cost:
        flash('Insufficient balance', 'danger')
        return redirect(url_for('song_detail', song_id=song_id))
    
    if song.available_tokens < tokens:
        flash('Not enough tokens available', 'danger')
        return redirect(url_for('song_detail', song_id=song_id))
    
    # Process investment
    current_user.balance -= cost
    song.available_tokens -= tokens
    song.raised_amount += cost
    
    # Check if user already has investment in this song
    investment = Investment.query.filter_by(
        user_id=current_user.id,
        song_id=song_id
    ).first()
    
    if investment:
        investment.tokens_owned += tokens
        investment.investment_amount += cost
    else:
        investment = Investment(
            user_id=current_user.id,
            song_id=song_id,
            tokens_owned=tokens,
            investment_amount=cost
        )
        db.session.add(investment)
    
    db.session.commit()
    flash(f'Successfully invested ${cost:.2f} for {tokens} tokens!', 'success')
    return redirect(url_for('song_detail', song_id=song_id))

@app.route('/create_song', methods=['GET', 'POST'])
@login_required
def create_song():
    if not current_user.is_artist:
        flash('Only artists can create songs', 'danger')
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        artist = Artist.query.filter_by(user_id=current_user.id).first()
        
        song = Song(
            artist_id=artist.id,
            title=request.form.get('title'),
            token_symbol=request.form.get('token_symbol'),
            total_tokens=int(request.form.get('total_tokens', 1000)),
            token_price=float(request.form.get('token_price', 1.0)),
            funding_goal=float(request.form.get('funding_goal', 100.0)),
            spotify_url=request.form.get('spotify_url'),
            available_tokens=int(request.form.get('total_tokens', 1000))
        )
        db.session.add(song)
        db.session.commit()
        
        # Add basic perks
        perks_data = [
            ('Basic', 10, 'Access to royalties'),
            ('VIP', 50, 'Royalties + Early access to new songs'),
            ('Premium', 100, 'Royalties + VIP + Free concert tickets')
        ]
        
        for tier, min_tokens, desc in perks_data:
            perk = Perk(
                song_id=song.id,
                tier=tier,
                min_tokens=min_tokens,
                description=desc
            )
            db.session.add(perk)
        
        db.session.commit()
        flash('Song token created successfully!', 'success')
        return redirect(url_for('dashboard'))
    
    return render_template('create_song.html')

# ==================== INITIALIZE DB ====================

def init_db():
    """Initialize database and add test data if empty"""
    with app.app_context():
        db.create_all()
        
        # Add some test data if database is empty
        if not User.query.first():
            # Create test artist
            artist_user = User(
                username='TestArtist',
                email='artist@test.com',
                password_hash=generate_password_hash('password'),
                is_artist=True
            )
            db.session.add(artist_user)
            db.session.commit()
            
            artist = Artist(
                user_id=artist_user.id,
                artist_name='Test Artist',
                bio='Rising indie artist',
                monthly_listeners=5000
            )
            db.session.add(artist)
            db.session.commit()
            
            # Create test song
            song = Song(
                artist_id=artist.id,
                title='Summer Vibes',
                token_symbol='SUMR',
                total_tokens=1000,
                token_price=2.0,
                funding_goal=500.0,
                monthly_streams=10000,
                projected_monthly_royalty=50.0
            )
            db.session.add(song)
            db.session.commit()

if __name__ == '__main__':
    init_db()
    app.run(debug=True)