import os
import random
import string
import sqlite3
from functools import wraps
from dotenv import load_dotenv  # For SECRET_KEY
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_socketio import SocketIO, join_room, leave_room, emit
from werkzeug.security import generate_password_hash, check_password_hash

# --- LOAD .env FILE FIRST ---
load_dotenv() # This now runs at the beginning

# --- App and SocketIO Initialization ---
app = Flask(__name__)
# NOW it can read from os.environ correctly
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY')
if not app.config['SECRET_KEY']:
    print("FATAL ERROR: SECRET_KEY not set in .env file. Using default, but this is INSECURE.")
    app.config['SECRET_KEY'] = 'your_super_secret_key_change_it'
    
socketio = SocketIO(app, cors_allowed_origins="*")

# --- Database Setup ---
DB_NAME = os.environ.get('DB_NAME', 'questions.db')

def setup_database():
    """Create and populate the SQLite database if it doesn't exist."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    # Questions table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS questions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        topic TEXT NOT NULL,
        question_text TEXT NOT NULL,
        option_a TEXT NOT NULL,
        option_b TEXT NOT NULL,
        option_c TEXT NOT NULL,
        option_d TEXT NOT NULL,
        correct_answer INTEGER NOT NULL
    )
    ''')
    
    # Users table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT UNIQUE NOT NULL,
        display_name TEXT NOT NULL,
        email TEXT,
        password_hash TEXT NOT NULL,
        avatar TEXT NOT NULL,
        games_played INTEGER DEFAULT 0,
        questions_answered INTEGER DEFAULT 0,
        correct_answers INTEGER DEFAULT 0
    )
    ''')

    # Invitations table (This is the CORRECT schema)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS invitations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_id INTEGER NOT NULL,
        receiver_user_id TEXT NOT NULL, 
        room_code TEXT NOT NULL,
        topic TEXT NOT NULL,
        is_active BOOLEAN DEFAULT 1,
        FOREIGN KEY (sender_id) REFERENCES users (id)
    )
    ''')
    
    # Add fallback questions if table is empty
    cursor.execute("SELECT COUNT(*) FROM questions")
    if cursor.fetchone()[0] == 0:
        # --- ADDED 30 QUESTIONS (5 PER TOPIC) ---
        fallback_questions = [
            # General
            ('General', 'What is the capital of France?', 'London', 'Berlin', 'Paris', 'Madrid', 2),
            ('General', 'What is 2 + 2?', '3', '4', '5', '6', 1),
            ('General', 'What is the largest ocean on Earth?', 'Atlantic', 'Indian', 'Arctic', 'Pacific', 3),
            ('General', 'What gas do plants breathe in?', 'Oxygen', 'Carbon Dioxide', 'Nitrogen', 'Hydrogen', 1),
            ('General', 'How many continents are there?', '5', '6', '7', '8', 2),
            # Science
            ('Science', 'What is the chemical symbol for water?', 'H2O', 'O2', 'CO2', 'NaCl', 0),
            ('Science', 'What planet is known as the Red Planet?', 'Earth', 'Mars', 'Jupiter', 'Venus', 1),
            ('Science', 'What is the powerhouse of the cell?', 'Nucleus', 'Ribosome', 'Mitochondrion', 'Chloroplast', 2),
            ('Science', 'What force keeps us on the ground?', 'Magnetism', 'Friction', 'Gravity', 'Tension', 2),
            ('Science', 'What is the hardest natural substance on Earth?', 'Gold', 'Iron', 'Diamond', 'Quartz', 2),
            # History
            ('History', 'Who was the first President of the United States?', 'Abraham Lincoln', 'Thomas Jefferson', 'George Washington', 'John Adams', 2),
            ('History', 'In what year did the Titanic sink?', '1912', '1905', '1898', '1920', 0),
            ('History', 'What ancient civilization built the pyramids?', 'Romans', 'Greeks', 'Mayans', 'Egyptians', 3),
            ('History', 'Who wrote "Romeo and Juliet"?', 'Charles Dickens', 'William Shakespeare', 'Jane Austen', 'Leo Tolstoy', 1),
            ('History', 'What was the main cause of the American Civil War?', 'Taxes', 'Slavery', 'Land disputes', 'Religion', 1),
            # Movies
            ('Movies', 'Who directed the movie "Jurassic Park"?', 'George Lucas', 'James Cameron', 'Steven Spielberg', 'Christopher Nolan', 2),
            ('Movies', 'What is the name of the wizard in "The Lord of the Rings"?', 'Dumbledore', 'Gandalf', 'Merlin', 'Voldemort', 1),
            ('Movies', 'Which movie features the character "Iron Man"?', 'The Dark Knight', 'The Avengers', 'Man of Steel', 'Spider-Man', 1),
            ('Movies', 'What is the famous line from "The Terminator"?', "I'll be back", "May the Force be with you", "Here's Johnny!", "I see dead people", 0),
            ('Movies', 'In "Star Wars", what is the weapon of a Jedi?', 'Laser gun', 'Lightsaber', 'Magic wand', 'Bow and arrow', 1),
            # Sports
            ('Sports', 'How many players are on a soccer team on the field?', '9', '10', '11', '12', 2),
            ('Sports', 'What sport is Michael Jordan famous for?', 'Baseball', 'Basketball', 'Football', 'Soccer', 1),
            ('Sports', 'In which sport would you perform a "slam dunk"?', 'Tennis', 'Volleyball', 'Basketball', 'Golf', 2),
            ('Sports', 'How often are the Summer Olympics held?', 'Every 2 years', 'Every 4 years', 'Every 6 years', 'Every 8 years', 1),
            ('Sports', 'Which country won the 2014 FIFA World Cup?', 'Brazil', 'Argentina', 'Germany', 'Spain', 2),
            # Geography
            ('Geography', 'What is the longest river in the world?', 'Amazon', 'Nile', 'Mississippi', 'Yangtze', 1),
            ('Geography', 'What is the largest desert in the world?', 'Sahara', 'Gobi', 'Kalahari', 'Antarctic', 3),
            ('Geography', 'What is the capital of Japan?', 'Beijing', 'Seoul', 'Tokyo', 'Bangkok', 2),
            ('Geography', 'In which country would you find the Eiffel Tower?', 'Italy', 'Spain', 'Germany', 'France', 3),
            ('Geography', 'What is the highest mountain in the world?', 'K2', 'Mount Everest', 'Kangchenjunga', 'Makalu', 1)
        ]
        cursor.executemany("INSERT INTO questions (topic, question_text, option_a, option_b, option_c, option_d, correct_answer) VALUES (?, ?, ?, ?, ?, ?, ?)", fallback_questions)
    
    conn.commit()
    conn.close()

# --- NO MORE AI FUNCTION ---

def get_questions_from_db(topic, num_questions=5):
    """Fetches questions from the database."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    # Get 5 random questions for the chosen topic
    cursor.execute("SELECT question_text, option_a, option_b, option_c, option_d, correct_answer FROM questions WHERE topic = ? ORDER BY RANDOM() LIMIT ?", (topic, num_questions))
    questions = cursor.fetchall()
    
    # If not enough questions for that topic, fill with 'General'
    if len(questions) < num_questions:
        needed = num_questions - len(questions)
        cursor.execute("SELECT question_text, option_a, option_b, option_c, option_d, correct_answer FROM questions WHERE topic = 'General' AND question_text NOT IN (?) ORDER BY RANDOM() LIMIT ?", (','.join([q[0] for q in questions]), needed))
        questions.extend(cursor.fetchall())
        
    conn.close()

    return [{
        'text': q[0],
        'options': [q[1], q[2], q[3], q[4]],
        'correct': q[5],
        'image': None
    } for q in questions]

def get_questions_for_room(topic, num_questions=5):
    """This function now ONLY gets questions from the database."""
    return get_questions_from_db(topic, num_questions)

# --- User Management ---
def get_user_by_id(user_id):
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    conn.close()
    return user

def get_user_by_user_id(user_id_str):
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id_str,))
    user = cursor.fetchone()
    conn.close()
    return user

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("You must be logged in to view this page.", "error")
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function

# --- Game State ---
rooms = {} # In-memory storage for game rooms.

def generate_room_code(length=6):
    """Generate a unique random uppercase room code."""
    while True:
        code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=length))
        if code not in rooms:
            return code

# --- Routes ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user_id_str = request.form['user_id']
        password = request.form['password']
        
        user = get_user_by_user_id(user_id_str)
        
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            return redirect(url_for('lobby'))
        else:
            flash('Invalid username or password.', 'error')
            
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        user_id_str = request.form['user_id']
        display_name = request.form['display_name']
        email = request.form.get('email')
        password = request.form['password']
        avatar = request.form.get('avatar', 'avatar1.png')
        
        if get_user_by_user_id(user_id_str):
            flash('User ID already taken.', 'error')
            return redirect(url_for('register'))
            
        password_hash = generate_password_hash(password)
        
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO users (user_id, display_name, email, password_hash, avatar) VALUES (?, ?, ?, ?, ?)",
                (user_id_str, display_name, email, password_hash, avatar)
            )
            conn.commit()
            
            # Log the user in immediately
            user = get_user_by_user_id(user_id_str)
            session['user_id'] = user['id']
            return redirect(url_for('lobby'))
        except sqlite3.IntegrityError:
            flash('An error occurred. User ID may be taken.', 'error')
        finally:
            conn.close()
            
    return render_template('register.html')

@app.route('/')
@app.route('/lobby')
@login_required
def lobby():
    user = get_user_by_id(session['user_id'])
    
    # Fetch and clear invitations
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # This query matches the table schema in setup_database()
    cursor.execute("""
        SELECT inv.room_code, inv.topic, u.display_name as sender_name
        FROM invitations inv
        JOIN users u ON inv.sender_id = u.id
        WHERE inv.receiver_user_id = ? AND inv.is_active = 1
    """, (user['user_id'],))
    invitations = cursor.fetchall()
    
    # Mark invitations as inactive (so they don't show again)
    cursor.execute("UPDATE invitations SET is_active = 0 WHERE receiver_user_id = ?", (user['user_id'],))
    conn.commit()
    conn.close()

    # These topics MUST match the topics in setup_database
    topics = ['General', 'Science', 'History', 'Movies', 'Sports', 'Geography']
    return render_template('index.html', user=user, topics=topics, invitations=invitations)

@app.route('/lobby_action', methods=['POST'])
@login_required
def lobby_action():
    action = request.form.get('action')
    topic = request.form.get('topic', 'General') # Default topic

    if action == 'create':
        room_code = generate_room_code()
        rooms[room_code] = {
            'players': {},
            'questions': get_questions_for_room(topic, 5), # <-- Set to 5 questions
            'current_question': 0,
            'topic': topic,
            'game_started': False
        }
        return redirect(url_for('quiz', room_code=room_code))
        
    elif action == 'join':
        room_code = request.form.get('room_code', '').upper()
        if room_code in rooms:
            if rooms[room_code]['game_started']:
                flash('This game has already started.', 'error')
                return redirect(url_for('lobby'))
            return redirect(url_for('quiz', room_code=room_code))
        else:
            flash('Invalid room code.', 'error')
            return redirect(url_for('lobby'))

    return redirect(url_for('lobby'))

@app.route('/invite', methods=['POST'])
@login_required
def invite_user():
    receiver_user_id = request.form.get('receiver_user_id')
    room_code = request.form.get('room_code')
    sender_id = session['user_id']
    
    if not receiver_user_id or not room_code:
        return jsonify({'success': False, 'message': 'Missing data.'}), 400
        
    receiver = get_user_by_user_id(receiver_user_id)
    if not receiver:
        return jsonify({'success': False, 'message': 'User not found.'})
        
    if room_code not in rooms:
        return jsonify({'success': False, 'message': 'Room not found.'})

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO invitations (sender_id, receiver_user_id, room_code, topic, is_active) VALUES (?, ?, ?, ?, 1)",
        (sender_id, receiver_user_id, room_code, rooms[room_code]['topic'])
    )
    conn.commit()
    conn.close()
    
    return jsonify({'success': True, 'message': 'Invitation sent!'})

@app.route('/join_invite', methods=['POST'])
@login_required
def join_room_via_invite():
    room_code = request.form.get('room_code')
    if room_code in rooms:
        if rooms[room_code]['game_started']:
            flash('This game has already started.', 'error')
            return redirect(url_for('lobby'))
        return redirect(url_for('quiz', room_code=room_code))
    flash('Room no longer exists.', 'error')
    return redirect(url_for('lobby'))


@app.route('/profile')
@login_required
def profile():
    user = get_user_by_id(session['user_id'])
    return render_template('profile.html', user=user)

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    return redirect(url_for('login'))

@app.route('/quiz/<room_code>')
@login_required
def quiz(room_code):
    if room_code not in rooms:
        flash('That room does not exist.', 'error')
        return redirect(url_for('lobby'))
    
    room = rooms[room_code]
    if room['game_started']:
        # Check if user is in the room. If not, boot them.
        user_is_in_room = False
        if 'user_id' in session:
            for sid, player in room['players'].items():
                if player['id'] == session['user_id']:
                    user_is_in_room = True
                    break
        if not user_is_in_room:
            flash('That game has already started.', 'error')
            return redirect(url_for('lobby'))
         
    return render_template('quiz.html', room_code=room_code)

# --- SocketIO Handlers ---
@socketio.on('join')
def on_join(data):
    # --- FIX: Check for session ---
    if 'user_id' not in session:
        emit('error', {'message': 'You are not logged in.'})
        return
    # --- End of Fix ---

    room_code = data['room_code']
    if room_code not in rooms:
        emit('error', {'message': 'Room not found.'})
        return
        
    room = rooms[room_code]
    
    if room['game_started']:
        # Allow re-connection
        for sid, player in room['players'].items():
            if player['id'] == session['user_id']:
                # Found player, update their SID
                old_sid = sid
                del room['players'][old_sid]
                
                room['players'][request.sid] = player # Add back with new SID
                join_room(room_code)
                emit('update_players', {'players': room['players']}, to=room_code)
                print(f"Player {player['name']} reconnected.")
                return
        
        # If not found, they can't join
        emit('error', {'message': 'Game has already started.'})
        return

    user = get_user_by_id(session['user_id'])
    
    # --- FIX: Check if user exists ---
    if not user:
        emit('error', {'message': 'User not found. Please log in again.'})
        return
    # --- End of Fix ---
    
    room['players'][request.sid] = {
        'id': user['id'],
        'name': user['display_name'],
        'avatar': user['avatar'],
        'score': 0,
        'answered': False
    }
    
    join_room(room_code)
    emit('update_players', {'players': room['players']}, to=room_code)

@socketio.on('disconnect')
def on_disconnect():
    for room_code, room in rooms.items():
        if request.sid in room['players']:
            player = room['players'].pop(request.sid) # Remove player
            print(f"Player {player['name']} disconnected.")
            emit('update_players', {'players': room['players']}, to=room_code)
            
            # If room is empty, delete it after a delay
            if not room['players'] and not room['game_started']:
                print(f"Room {room_code} is empty, deleting.")
                del rooms[room_code]
            break

@socketio.on('start_game')
def on_start_game(data):
    room_code = data['room_code']
    if room_code not in rooms:
        return
        
    room = rooms[room_code]
    # Check if user is the host (first player to join)
    if list(room['players'].values())[0]['id'] == session['user_id']:
        room['game_started'] = True
        emit('game_started', to=room_code)
        send_next_question(room_code)

def send_next_question(room_code):
    if room_code not in rooms:
        return # Room was deleted
        
    room = rooms[room_code]
    q_index = room['current_question']
    
    if q_index >= len(room['questions']):
        # Game Over
        emit('game_over', {'players': room['players']}, to=room_code)
        # Update stats
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        for player in room['players'].values():
            cursor.execute("""
                UPDATE users 
                SET games_played = games_played + 1
                WHERE id = ?
            """, (player['id'],))
        conn.commit()
        conn.close()
        # Clean up room after game
        print(f"Game over for room {room_code}. Deleting.")
        del rooms[room_code]
    else:
        # Send next question
        question = room['questions'][q_index]
        for player in room['players'].values():
            player['answered'] = False
            
        emit('next_question', {
            'index': q_index + 1,
            'total': len(room['questions']),
            'text': question['text'],
            'options': question['options'],
            'image': question.get('image')
        }, to=room_code)

@socketio.on('submit_answer')
def on_submit_answer(data):
    # --- FIX: Check for session ---
    if 'user_id' not in session:
        emit('error', {'message': 'You are not logged in.'})
        return
    # --- End of Fix ---

    room_code = data['room_code']
    answer_index = data['answer_index']
    time_taken = data.get('time_taken', 10) # Default time if not provided
    
    if room_code not in rooms or request.sid not in rooms[room_code]['players']:
        return
        
    room = rooms[room_code]
    player = room['players'][request.sid]
    
    if player['answered']:
        return # Already answered
        
    player['answered'] = True
    
    question = room['questions'][room['current_question']]
    
    # Calculate score
    if answer_index == question['correct']:
        # Base score 100 + time bonus (max 50)
        score_to_add = 100 + int(50 * (time_taken / 10))
        player['score'] += score_to_add
        
        # Update DB stats
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE users
            SET questions_answered = questions_answered + 1,
                correct_answers = correct_answers + 1
            WHERE id = ?
        """, (player['id'],))
        conn.commit()
        conn.close()
    else:
        # Update DB stats (answered, but not correct)
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE users
            SET questions_answered = questions_answered + 1
            WHERE id = ?
        """, (player['id'],))
        conn.commit()
        conn.close()

    # Check if all players have answered
    all_answered = all(p['answered'] for p in room['players'].values())
    if all_answered:
        emit('question_result', {
            'correct_answer': question['correct'],
            'players': room['players']
        }, to=room_code)
        
        room['current_question'] += 1
        socketio.sleep(3) # Wait 3 seconds before next question
        send_next_question(room_code)

# --- Main Execution ---
if __name__ == '__main__':
    # load_dotenv() is now at the top
    
    # Ensure DB is set up before running
    setup_database() 
    
    port = int(os.environ.get('PORT', 5000))
    host = os.environ.get('HOST', '0.0.0.0')
    debug = os.environ.get('FLASK_DEBUG', 'True').lower() == 'true'
    
    print("Database setup complete.")
    socketio.run(app, host=host, port=port, debug=debug)

