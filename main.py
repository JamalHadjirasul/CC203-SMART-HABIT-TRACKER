from flask import Flask, render_template, request, redirect, session, url_for, abort, flash
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, date, timedelta
import os

app = Flask(__name__, static_folder='.', static_url_path='/static')
app.secret_key = "smart_habit_tracker_secret"

basedir = os.path.abspath(os.path.dirname(__file__))
instance_folder = os.path.join(basedir, 'instance')
os.makedirs(instance_folder, exist_ok=True)

db_path = os.path.join(instance_folder, 'habit_tracker.db')
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    habits = db.relationship('Habit', backref='user', lazy=True, cascade='all, delete-orphan')
    habit_logs = db.relationship('HabitLog', backref='user', lazy=True, cascade='all, delete-orphan')
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Habit(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=True)
    category = db.Column(db.String(50), nullable=False, default='General')
    frequency = db.Column(db.String(20), nullable=False, default='Daily')
    color = db.Column(db.String(20), nullable=False, default='#4CAF50')
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    logs = db.relationship('HabitLog', backref='habit', lazy=True, cascade='all, delete-orphan')
    
    def get_current_streak(self):
        logs = HabitLog.query.filter_by(habit_id=self.id).order_by(HabitLog.completed_date.desc()).all()
        if not logs:
            return 0
        
        dates = sorted(set([log.completed_date for log in logs]), reverse=True)
        if not dates:
            return 0
        
        today = date.today()
        yesterday = today - timedelta(days=1)
        
        most_recent = dates[0]
        if most_recent < yesterday:
            return 0
        
        streak = 1
        current_date = most_recent
        
        for i in range(1, len(dates)):
            expected_date = current_date - timedelta(days=1)
            if dates[i] == expected_date:
                streak += 1
                current_date = dates[i]
            else:
                break
        
        return streak
    
    def get_total_completions(self):
        return HabitLog.query.filter_by(habit_id=self.id).count()
    
    def is_completed_today(self):
        today = date.today()
        return HabitLog.query.filter_by(habit_id=self.id, completed_date=today).first() is not None

class HabitLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    habit_id = db.Column(db.Integer, db.ForeignKey('habit.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    completed_date = db.Column(db.Date, nullable=False, default=date.today)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    
    __table_args__ = (db.UniqueConstraint('habit_id', 'completed_date', name='unique_habit_date'),)

@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('dashboard'))
    return render_template('Homepage.html')

@app.route('/loginpage')
def loginpage():
    return render_template('Loginpage.html')

@app.route('/about')
def aboutpage():
    return render_template('Aboutpage.html')

@app.route('/registerpage')
def registerpage():
    return render_template('Register.html')

@app.route('/dashboard')
def dashboard():
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        current_user = User.query.filter_by(username=session['username']).first()
        if not current_user:
            flash('User not found. Please log in again.', 'error')
            return redirect(url_for('loginpage'))
        
        habits = Habit.query.filter_by(user_id=current_user.id, is_active=True).order_by(Habit.created_at.desc()).all()
        
        total_habits = len(habits)
        completed_today = sum(1 for habit in habits if habit.is_completed_today())
        total_completions = sum(habit.get_total_completions() for habit in habits)
        longest_streak = max([habit.get_current_streak() for habit in habits] or [0])
        
        recent_logs = HabitLog.query.filter_by(user_id=current_user.id).order_by(HabitLog.completed_date.desc()).limit(10).all()
        
        week_ago = date.today() - timedelta(days=7)
        weekly_completions = HabitLog.query.filter(
            HabitLog.user_id == current_user.id,
            HabitLog.completed_date >= week_ago
        ).count()

        return render_template(
            'Dashboard.html',
            username=current_user.username,
            is_admin=current_user.is_admin,
            habits=habits,
            total_habits=total_habits,
            completed_today=completed_today,
            total_completions=total_completions,
            longest_streak=longest_streak,
            recent_logs=recent_logs,
            weekly_completions=weekly_completions,
        )
    except Exception as e:
        flash('An error occurred while loading the dashboard. Please try again.', 'error')
        print(f"Dashboard error: {str(e)}")
        import traceback
        traceback.print_exc()
        return redirect(url_for('index'))

@app.route('/login', methods=['POST'])
def login():
    if request.method == 'POST':
        try:
            username = request.form['username']
            password = request.form['password']
            
            if not username or not password:
                flash('Username and password are required.', 'error')
                return redirect(url_for('loginpage'))
            
            user = User.query.filter_by(username=username).first()

            if user and user.check_password(password):
                session['username'] = username
                flash('Welcome back! Let\'s continue building great habits! 🎉', 'success')
                return redirect(url_for('dashboard'))
            else:
                flash('Invalid username or password. Please try again.', 'error')
        except Exception as e:
            flash('An error occurred during login. Please try again.', 'error')
            print(f"Login error: {str(e)}")
    
    return redirect(url_for('loginpage'))

@app.route('/register', methods=['POST'])
def register():
    if request.method == 'POST':
        try:
            username = request.form['new_username']
            password = request.form['new_password']
            
            if not username or not password:
                flash('Username and password are required.', 'error')
                return redirect(url_for('registerpage'))
            
            user = User.query.filter_by(username=username).first()
            if user:
                flash('Username already exists. Please choose a different username.', 'error')
                return redirect(url_for('registerpage'))
            
            is_first_user = User.query.first() is None
            new_user = User(username=username, is_admin=is_first_user)
            new_user.set_password(password)
            db.session.add(new_user)
            db.session.commit()
            
            session['username'] = username
            flash('Account created successfully! Welcome to Smart Habit Tracker! 🎉', 'success')
            return redirect(url_for('dashboard'))
        except Exception as e:
            db.session.rollback()
            flash('An error occurred during registration. Please try again.', 'error')
            print(f"Registration error: {str(e)}")
            return redirect(url_for('registerpage'))

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('index'))

@app.route('/habit/create', methods=['POST'])
def create_habit():
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        current_user = User.query.filter_by(username=session['username']).first()
        if not current_user:
            flash('User not found. Please log in again.', 'error')
            return redirect(url_for('loginpage'))
        
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        category = request.form.get('category', 'General').strip()
        frequency = request.form.get('frequency', 'Daily').strip()
        color = request.form.get('color', '#4CAF50').strip()

        if not name:
            flash('Habit name is required', 'error')
            return redirect(url_for('dashboard'))

        new_habit = Habit(
            name=name,
            description=description,
            category=category,
            frequency=frequency,
            color=color,
            user_id=current_user.id
        )
        db.session.add(new_habit)
        db.session.commit()
        flash('Habit created successfully!', 'success')
        return redirect(url_for('dashboard'))
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while creating the habit. Please try again.', 'error')
        print(f"Habit creation error: {str(e)}")
        return redirect(url_for('dashboard'))

@app.route('/habit/<int:habit_id>/complete', methods=['POST'])
def complete_habit(habit_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        current_user = User.query.filter_by(username=session['username']).first()
        if not current_user:
            flash('User not found. Please log in again.', 'error')
            return redirect(url_for('loginpage'))
        
        habit = Habit.query.get_or_404(habit_id)

        if habit.user_id != current_user.id:
            flash('You do not have permission to complete this habit.', 'error')
            return redirect(url_for('dashboard'))

        today = date.today()
        notes = request.form.get('notes', '').strip()

        existing_log = HabitLog.query.filter_by(
            habit_id=habit_id,
            completed_date=today
        ).first()

        if existing_log:
            flash('Habit already completed today!', 'info')
        else:
            new_log = HabitLog(
                habit_id=habit_id,
                user_id=current_user.id,
                completed_date=today,
                notes=notes
            )
            db.session.add(new_log)
            db.session.commit()
            flash('Habit completed! Keep up the great work! 🎉', 'success')

        return redirect(url_for('dashboard'))
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while completing the habit. Please try again.', 'error')
        print(f"Habit completion error: {str(e)}")
        return redirect(url_for('dashboard'))

@app.route('/habit/<int:habit_id>/delete', methods=['POST'])
def delete_habit(habit_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        current_user = User.query.filter_by(username=session['username']).first()
        if not current_user:
            flash('User not found. Please log in again.', 'error')
            return redirect(url_for('loginpage'))
        
        habit = Habit.query.get_or_404(habit_id)

        if habit.user_id != current_user.id:
            flash('You do not have permission to delete this habit.', 'error')
            return redirect(url_for('dashboard'))

        db.session.delete(habit)
        db.session.commit()
        flash('Habit deleted successfully', 'info')
        return redirect(url_for('dashboard'))
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while deleting the habit. Please try again.', 'error')
        print(f"Habit deletion error: {str(e)}")
        return redirect(url_for('dashboard'))

@app.route('/habit/<int:habit_id>/edit', methods=['POST'])
def edit_habit(habit_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        current_user = User.query.filter_by(username=session['username']).first()
        if not current_user:
            flash('User not found. Please log in again.', 'error')
            return redirect(url_for('loginpage'))
        
        habit = Habit.query.get_or_404(habit_id)

        if habit.user_id != current_user.id:
            flash('You do not have permission to edit this habit.', 'error')
            return redirect(url_for('dashboard'))

        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        category = request.form.get('category', '').strip()
        frequency = request.form.get('frequency', '').strip()
        color = request.form.get('color', '').strip()

        if name:
            habit.name = name
        if description is not None:
            habit.description = description
        if category:
            habit.category = category
        if frequency:
            habit.frequency = frequency
        if color:
            habit.color = color

        db.session.commit()
        flash('Habit updated successfully!', 'success')
        return redirect(url_for('dashboard'))
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while updating the habit. Please try again.', 'error')
        print(f"Habit update error: {str(e)}")
        return redirect(url_for('dashboard'))

@app.route('/habit/<int:habit_id>/toggle', methods=['POST'])
def toggle_habit(habit_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    current_user = User.query.filter_by(username=session['username']).first()
    habit = Habit.query.get_or_404(habit_id)

    if habit.user_id != current_user.id:
        abort(403)

    habit.is_active = not habit.is_active
    db.session.commit()
    return redirect(url_for('dashboard'))

@app.route('/habit/<int:habit_id>/stats')
def habit_stats(habit_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    current_user = User.query.filter_by(username=session['username']).first()
    habit = Habit.query.get_or_404(habit_id)

    if habit.user_id != current_user.id:
        abort(403)

    thirty_days_ago = date.today() - timedelta(days=30)
    logs = HabitLog.query.filter(
        HabitLog.habit_id == habit_id,
        HabitLog.completed_date >= thirty_days_ago
    ).order_by(HabitLog.completed_date.desc()).all()

    streak = habit.get_current_streak()
    total_completions = habit.get_total_completions()
    
    return render_template(
        'HabitStats.html',
        habit=habit,
        logs=logs,
        streak=streak,
        total_completions=total_completions
    )

@app.route('/change_password', methods=['POST'])
def change_password():
    if 'username' not in session:
        return redirect(url_for('index'))
    current_user = User.query.filter_by(username=session['username']).first()
    current_password = request.form.get('current_password', '')
    new_password = request.form.get('new_password', '')
    if not current_user.check_password(current_password):
        return redirect(url_for('dashboard'))
    if not new_password:
        return redirect(url_for('dashboard'))
    current_user.set_password(new_password)
    db.session.commit()
    return redirect(url_for('dashboard'))

def init_db():
    with app.app_context():
        try:
            db.create_all()
            if os.path.exists(db_path):
                file_size = os.path.getsize(db_path)
                print(f"Database initialized successfully!")
                print(f"Location: {db_path}")
                print(f"Size: {file_size} bytes")
                print(f"Tables: User, Habit, HabitLog")
            else:
                print(f"Warning: Database file not found at {db_path}")
        except Exception as e:
            print(f"Error initializing database: {str(e)}")
            import traceback
            traceback.print_exc()

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
