document.addEventListener('DOMContentLoaded', () => {
    // Check if socket is available (it won't be on login/register pages)
    if (typeof io === 'undefined') {
        return;
    }

    const socket = io();

    // --- Page Element References ---
    const playerList = document.getElementById('player-list');
    const startGameBtn = document.getElementById('start-game-btn');
    const inviteBtn = document.getElementById('invite-btn');
    const inviteUserIdInput = document.getElementById('invite-user-id');
    const inviteStatus = document.getElementById('invite-status');

    const screens = {
        waiting: document.getElementById('waiting-screen'),
        question: document.getElementById('question-screen'),
        result: document.getElementById('result-screen'),
        leaderboard: document.getElementById('leaderboard-screen')
    };

    const questionCounter = document.getElementById('question-counter');
    const timerBar = document.getElementById('timer-bar');
    const questionText = document.getElementById('question-text');
    const questionImage = document.getElementById('question-image');
    const optionsGrid = document.getElementById('options-grid');
    const resultTitle = document.getElementById('result-title');
    const correctAnswerText = document.getElementById('correct-answer-text');
    const leaderboardList = document.getElementById('leaderboard-list');

    // --- Game State Variables ---
    let questionTimer;
    let timeRemaining = 0;
    const QUESTION_DURATION = 10; // 10 seconds per question

    // --- Utility Functions ---
    const showScreen = (screenName) => {
        if (!screens[screenName]) return; // Exit if screen doesn't exist
        Object.values(screens).forEach(screen => {
            if(screen) screen.classList.remove('active');
        });
        screens[screenName].classList.add('active');
    };

    const updatePlayerList = (players) => {
        if (!playerList) return;
        playerList.innerHTML = '';
        Object.values(players).forEach(player => {
            playerList.innerHTML += `
                <div class="player-card">
                    <img src="/static/img/${player.avatar}" alt="${player.name}">
                    <div class="player-info">
                        <span class="name">${player.name}</span>
                        <span class="score">Score: ${player.score}</span>
                    </div>
                </div>`;
        });
    };

    // --- Socket.IO Event Handlers ---
    socket.on('connect', () => {
        console.log('Connected to server.');
        // ROOM_CODE is passed from quiz.html
        socket.emit('join', { room_code: ROOM_CODE });
    });

    socket.on('error', (data) => {
        alert(data.message);
        window.location.href = "/"; // Redirect to lobby on error
    });

    socket.on('update_players', (data) => {
        updatePlayerList(data.players);
        // Show "Start Game" button if user is the host (first player in list)
        if (startGameBtn && Object.keys(data.players)[0] === socket.id) {
            startGameBtn.style.display = 'block';
        }
    });

    socket.on('game_started', () => {
        if (startGameBtn) startGameBtn.style.display = 'none';
        if (inviteBtn) inviteBtn.disabled = true; // Disable invites
        showScreen('question');
    });

    socket.on('next_question', (data) => {
        showScreen('question');
        questionCounter.innerText = `Question ${data.index}/${data.total}`;
        questionText.innerText = data.text;
        
        // Handle image
        if (data.image) {
            questionImage.src = data.image;
            questionImage.style.display = 'block';
        } else {
            questionImage.style.display = 'none';
        }

        // Create option buttons
        optionsGrid.innerHTML = '';
        data.options.forEach((option, index) => {
            const button = document.createElement('button');
            button.className = 'option-btn';
            button.innerText = option;
            button.onclick = () => submitAnswer(index, button);
            optionsGrid.appendChild(button);
        });

        // Start timer
        timeRemaining = QUESTION_DURATION;
        timerBar.style.width = '100%';
        clearInterval(questionTimer);
        questionTimer = setInterval(() => {
            timeRemaining -= 0.1;
            let percent = (timeRemaining / QUESTION_DURATION) * 100;
            timerBar.style.width = `${percent}%`;
            
            if (timeRemaining <= 0) {
                clearInterval(questionTimer);
                // Time's up! Client automatically submits a "wrong" answer
                submitAnswer(-1, null); // -1 indicates time-up
            }
        }, 100);
    });
    
    socket.on('question_result', (data) => {
        clearInterval(questionTimer);
        showScreen('result');
        
        const { correct_answer, players } = data;
        const optionButtons = optionsGrid.querySelectorAll('.option-btn');
        
        let myButton = Array.from(optionButtons).find(btn => btn.style.borderWidth === '4px'); // Find the button I clicked
        
        // Show correct/wrong answer
        optionButtons.forEach((btn, index) => {
             btn.disabled = true;
             if (index === correct_answer) {
                 btn.classList.add('correct');
                 correctAnswerText.innerText = btn.innerText;
             }
        });

        if (myButton && !myButton.classList.contains('correct')) {
            myButton.classList.add('wrong');
            resultTitle.innerText = "Incorrect!";
        } else if (myButton && myButton.classList.contains('correct')) {
            resultTitle.innerText = "Correct!";
        } else {
            resultTitle.innerText = "Time's Up!";
        }

        updatePlayerList(players);
    });

    socket.on('game_over', (data) => {
        clearInterval(questionTimer);
        showScreen('leaderboard');
        leaderboardList.innerHTML = '';
        Object.values(data.players)
            .sort((a, b) => b.score - a.score) // Sort by score
            .forEach((player, index) => {
                leaderboardList.innerHTML += `<li><span>${index + 1}. ${player.name}</span><strong>${player.score}</strong></li>`;
            });
    });

    // --- Client-Side Actions ---
    const submitAnswer = (answerIndex, button) => {
        // Stop the timer and disable all buttons
        clearInterval(questionTimer);
        optionsGrid.querySelectorAll('.option-btn').forEach(btn => btn.disabled = true);
        
        if (button) {
            button.style.borderWidth = '4px'; // Mark as selected
        }

        socket.emit('submit_answer', {
            room_code: ROOM_CODE,
            answer_index: answerIndex,
            time_taken: timeRemaining // Send time *remaining*
        });
    };

    if (startGameBtn) {
        startGameBtn.addEventListener('click', () => {
            socket.emit('start_game', { room_code: ROOM_CODE });
            startGameBtn.style.display = 'none';
        });
    }

    if (inviteBtn) {
        inviteBtn.addEventListener('click', () => {
            const receiverId = inviteUserIdInput.value;
            if (!receiverId) {
                inviteStatus.innerText = 'Please enter a User ID.';
                return;
            }
            
            fetch('/send_invite', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                },
                body: `receiver_id=${receiverId}&room_code=${ROOM_CODE}`
            })
            .then(res => res.json())
            .then(data => {
                inviteStatus.innerText = data.message;
                inviteStatus.style.color = data.success ? 'green' : 'red';
                if(data.success) {
                    inviteUserIdInput.value = '';
                }
            })
            .catch(err => {
                console.error(err);
                inviteStatus.innerText = 'An error occurred.';
                inviteStatus.style.color = 'red';
            });
        });
    }
});