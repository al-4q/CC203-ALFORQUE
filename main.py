from flask import Flask, render_template, request, redirect, session, url_for, abort, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, date, timedelta
import os

app = Flask(__name__, static_folder='.', static_url_path='/static')
app.secret_key = "library_management_system_secret"

basedir = os.path.abspath(os.path.dirname(__file__))
instance_folder = os.path.join(basedir, 'instance')
os.makedirs(instance_folder, exist_ok=True)

db_path = os.path.join(instance_folder, 'library_management.db')
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Book(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    author = db.Column(db.String(150), nullable=False)
    isbn = db.Column(db.String(50), unique=True, nullable=True)
    category = db.Column(db.String(50), nullable=False, default='General')
    total_copies = db.Column(db.Integer, nullable=False, default=1)
    available_copies = db.Column(db.Integer, nullable=False, default=1)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    loans = db.relationship('Loan', backref='book', lazy=True, cascade='all, delete-orphan')
    
    def get_loaned_count(self):
        return Loan.query.filter_by(book_id=self.id, return_date=None).count()
    
    def is_available(self):
        return self.available_copies > 0

class Borrower(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), nullable=True)
    phone = db.Column(db.String(20), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    loans = db.relationship('Loan', backref='borrower', lazy=True, cascade='all, delete-orphan')
    
    def get_active_loans_count(self):
        return Loan.query.filter_by(borrower_id=self.id, return_date=None).count()

class Loan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), nullable=False)
    borrower_id = db.Column(db.Integer, db.ForeignKey('borrower.id'), nullable=False)
    loan_date = db.Column(db.Date, nullable=False, default=date.today)
    due_date = db.Column(db.Date, nullable=False)
    return_date = db.Column(db.Date, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    
    def is_overdue(self):
        if self.return_date:
            return False
        return date.today() > self.due_date
    
    def get_days_overdue(self):
        if not self.is_overdue():
            return 0
        return (date.today() - self.due_date).days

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
        
        # Library Statistics
        total_books = Book.query.count()
        total_borrowers = Borrower.query.count()
        active_loans = Loan.query.filter_by(return_date=None).count()
        overdue_loans = Loan.query.filter_by(return_date=None).all()
        overdue_count = sum(1 for loan in overdue_loans if loan.is_overdue())
        
        # Recent activity
        recent_loans = Loan.query.order_by(Loan.created_at.desc()).limit(10).all()
        recent_books = Book.query.order_by(Book.created_at.desc()).all()
        all_borrowers = Borrower.query.all()
        
        # Available books
        available_books = Book.query.filter(Book.available_copies > 0).count()

        return render_template(
            'Dashboard.html',
            username=current_user.username,
            is_admin=current_user.is_admin,
            total_books=total_books,
            total_borrowers=total_borrowers,
            active_loans=active_loans,
            overdue_count=overdue_count,
            available_books=available_books,
            recent_loans=recent_loans,
            recent_books=recent_books,
            all_borrowers=all_borrowers,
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
                flash('Welcome back! Ready to manage the library! 📚', 'success')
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
            flash('Account created successfully! Welcome to Library Management System! 📚', 'success')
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

# Book Management Routes
@app.route('/book/create', methods=['POST'])
def create_book():
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        title = request.form.get('title', '').strip()
        author = request.form.get('author', '').strip()
        isbn = request.form.get('isbn', '').strip()
        category = request.form.get('category', 'General').strip()
        total_copies = int(request.form.get('total_copies', 1))
        description = request.form.get('description', '').strip()

        if not title or not author:
            flash('Title and author are required', 'error')
            return redirect(url_for('dashboard'))

        if isbn:
            existing_book = Book.query.filter_by(isbn=isbn).first()
            if existing_book:
                flash('A book with this ISBN already exists.', 'error')
                return redirect(url_for('dashboard'))

        new_book = Book(
            title=title,
            author=author,
            isbn=isbn if isbn else None,
            category=category,
            total_copies=total_copies,
            available_copies=total_copies,
            description=description
        )
        db.session.add(new_book)
        db.session.commit()
        flash('Book added successfully!', 'success')
        return redirect(url_for('dashboard'))
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while adding the book. Please try again.', 'error')
        print(f"Book creation error: {str(e)}")
        return redirect(url_for('dashboard'))

@app.route('/book/<int:book_id>/delete', methods=['POST'])
def delete_book(book_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        book = Book.query.get_or_404(book_id)
        
        # Check if book has active loans
        active_loans = Loan.query.filter_by(book_id=book_id, return_date=None).count()
        if active_loans > 0:
            flash(f'Cannot delete book. There are {active_loans} active loan(s) for this book.', 'error')
            return redirect(url_for('dashboard'))

        db.session.delete(book)
        db.session.commit()
        flash('Book deleted successfully', 'info')
        return redirect(url_for('dashboard'))
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while deleting the book. Please try again.', 'error')
        print(f"Book deletion error: {str(e)}")
        return redirect(url_for('dashboard'))

@app.route('/book/<int:book_id>/edit', methods=['POST'])
def edit_book(book_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        book = Book.query.get_or_404(book_id)

        title = request.form.get('title', '').strip()
        author = request.form.get('author', '').strip()
        isbn = request.form.get('isbn', '').strip()
        category = request.form.get('category', '').strip()
        total_copies = request.form.get('total_copies', '').strip()
        description = request.form.get('description', '').strip()

        if title:
            book.title = title
        if author:
            book.author = author
        if isbn:
            existing_book = Book.query.filter_by(isbn=isbn).first()
            if existing_book and existing_book.id != book_id:
                flash('A book with this ISBN already exists.', 'error')
                return redirect(url_for('dashboard'))
            book.isbn = isbn
        if category:
            book.category = category
        if total_copies:
            new_total = int(total_copies)
            loaned = book.get_loaned_count()
            if new_total < loaned:
                flash(f'Cannot reduce copies below {loaned} (currently loaned).', 'error')
                return redirect(url_for('dashboard'))
            book.total_copies = new_total
            book.available_copies = new_total - loaned
        if description is not None:
            book.description = description

        db.session.commit()
        flash('Book updated successfully!', 'success')
        return redirect(url_for('dashboard'))
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while updating the book. Please try again.', 'error')
        print(f"Book update error: {str(e)}")
        return redirect(url_for('dashboard'))

# Borrower Management Routes
@app.route('/borrower/create', methods=['POST'])
def create_borrower():
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        student_id = request.form.get('student_id', '').strip()
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()

        if not student_id or not name:
            flash('Student ID and name are required', 'error')
            return redirect(url_for('dashboard'))

        existing_borrower = Borrower.query.filter_by(student_id=student_id).first()
        if existing_borrower:
            flash('A borrower with this Student ID already exists.', 'error')
            return redirect(url_for('dashboard'))

        new_borrower = Borrower(
            student_id=student_id,
            name=name,
            email=email if email else None,
            phone=phone if phone else None
        )
        db.session.add(new_borrower)
        db.session.commit()
        flash('Borrower added successfully!', 'success')
        return redirect(url_for('dashboard'))
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while adding the borrower. Please try again.', 'error')
        print(f"Borrower creation error: {str(e)}")
        return redirect(url_for('dashboard'))

@app.route('/borrower/<int:borrower_id>/delete', methods=['POST'])
def delete_borrower(borrower_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        borrower = Borrower.query.get_or_404(borrower_id)
        
        # Check if borrower has active loans
        active_loans = Loan.query.filter_by(borrower_id=borrower_id, return_date=None).count()
        if active_loans > 0:
            flash(f'Cannot delete borrower. There are {active_loans} active loan(s) for this borrower.', 'error')
            return redirect(url_for('dashboard'))

        db.session.delete(borrower)
        db.session.commit()
        flash('Borrower deleted successfully', 'info')
        return redirect(url_for('dashboard'))
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while deleting the borrower. Please try again.', 'error')
        print(f"Borrower deletion error: {str(e)}")
        return redirect(url_for('dashboard'))

@app.route('/borrower/<int:borrower_id>/edit', methods=['POST'])
def edit_borrower(borrower_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        borrower = Borrower.query.get_or_404(borrower_id)

        student_id = request.form.get('student_id', '').strip()
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()

        if student_id and student_id != borrower.student_id:
            existing_borrower = Borrower.query.filter_by(student_id=student_id).first()
            if existing_borrower:
                flash('A borrower with this Student ID already exists.', 'error')
                return redirect(url_for('dashboard'))
            borrower.student_id = student_id
        if name:
            borrower.name = name
        if email is not None:
            borrower.email = email if email else None
        if phone is not None:
            borrower.phone = phone if phone else None

        db.session.commit()
        flash('Borrower updated successfully!', 'success')
        return redirect(url_for('dashboard'))
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while updating the borrower. Please try again.', 'error')
        print(f"Borrower update error: {str(e)}")
        return redirect(url_for('dashboard'))

# Loan Management Routes
@app.route('/loan/create', methods=['POST'])
def create_loan():
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        book_id = int(request.form.get('book_id'))
        borrower_id = int(request.form.get('borrower_id'))
        due_days = int(request.form.get('due_days', 14))

        book = Book.query.get_or_404(book_id)
        borrower = Borrower.query.get_or_404(borrower_id)

        if not book.is_available():
            flash('This book is not available. All copies are currently loaned.', 'error')
            return redirect(url_for('dashboard'))

        due_date = date.today() + timedelta(days=due_days)

        new_loan = Loan(
            book_id=book_id,
            borrower_id=borrower_id,
            loan_date=date.today(),
            due_date=due_date
        )
        book.available_copies -= 1
        db.session.add(new_loan)
        db.session.commit()
        flash(f'Book "{book.title}" loaned to {borrower.name} successfully!', 'success')
        return redirect(url_for('dashboard'))
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while creating the loan. Please try again.', 'error')
        print(f"Loan creation error: {str(e)}")
        return redirect(url_for('dashboard'))

@app.route('/loan/<int:loan_id>/return', methods=['POST'])
def return_loan(loan_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        loan = Loan.query.get_or_404(loan_id)

        if loan.return_date:
            flash('This book has already been returned.', 'info')
            return redirect(url_for('dashboard'))

        loan.return_date = date.today()
        loan.book.available_copies += 1
        db.session.commit()
        flash(f'Book "{loan.book.title}" returned successfully!', 'success')
        return redirect(url_for('dashboard'))
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while returning the book. Please try again.', 'error')
        print(f"Loan return error: {str(e)}")
        return redirect(url_for('dashboard'))

@app.route('/reports')
def reports():
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        total_books = Book.query.count()
        total_borrowers = Borrower.query.count()
        total_loans = Loan.query.count()
        active_loans = Loan.query.filter_by(return_date=None).count()
        returned_loans = Loan.query.filter(Loan.return_date.isnot(None)).count()
        
        overdue_loans = [loan for loan in Loan.query.filter_by(return_date=None).all() if loan.is_overdue()]
        overdue_count = len(overdue_loans)
        
        # Most borrowed books
        from sqlalchemy import func
        most_borrowed = db.session.query(
            Book, func.count(Loan.id).label('loan_count')
        ).join(Loan).group_by(Book.id).order_by(func.count(Loan.id).desc()).limit(10).all()
        
        # Recent loans
        recent_loans = Loan.query.order_by(Loan.created_at.desc()).limit(20).all()
        
        return render_template(
            'Reports.html',
            total_books=total_books,
            total_borrowers=total_borrowers,
            total_loans=total_loans,
            active_loans=active_loans,
            returned_loans=returned_loans,
            overdue_count=overdue_count,
            overdue_loans=overdue_loans,
            most_borrowed=most_borrowed,
            recent_loans=recent_loans
        )
    except Exception as e:
        flash('An error occurred while loading reports. Please try again.', 'error')
        print(f"Reports error: {str(e)}")
        return redirect(url_for('dashboard'))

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

# API Routes for AJAX
@app.route('/api/books')
def api_books():
    if 'username' not in session:
        return jsonify([])
    books = Book.query.all()
    return jsonify([{
        'id': book.id,
        'title': book.title,
        'author': book.author,
        'available_copies': book.available_copies,
        'isbn': book.isbn
    } for book in books])

@app.route('/api/borrowers')
def api_borrowers():
    if 'username' not in session:
        return jsonify([])
    borrowers = Borrower.query.all()
    return jsonify([{
        'id': borrower.id,
        'name': borrower.name,
        'student_id': borrower.student_id
    } for borrower in borrowers])

def init_db():
    with app.app_context():
        try:
            db.create_all()
            if os.path.exists(db_path):
                file_size = os.path.getsize(db_path)
                print(f"Database initialized successfully!")
                print(f"Location: {db_path}")
                print(f"Size: {file_size} bytes")
                print(f"Tables: User, Book, Borrower, Loan")
            else:
                print(f"Warning: Database file not found at {db_path}")
        except Exception as e:
            print(f"Error initializing database: {str(e)}")
            import traceback
            traceback.print_exc()

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
