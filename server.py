from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import sqlite3
import json
import os
from datetime import datetime
import pytz

app = Flask(__name__)
app.secret_key = "super_secret_key_for_session"
DB_NAME = "tournament.db"
ADMIN_PASSWORD = "13371337A"

def calculate_kd(kills, deaths):
    if deaths == 0:
        return round(float(kills), 2)
    return round(kills / deaths, 2)

def get_moscow_time():
    """Возвращает текущее время по МСК в красивом формате."""
    tz = pytz.timezone('Europe/Moscow')
    return datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S')

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    cursor.execute('CREATE TABLE IF NOT EXISTS teams (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL)')
    cursor.execute('CREATE TABLE IF NOT EXISTS players (id INTEGER PRIMARY KEY AUTOINCREMENT, nickname TEXT UNIQUE NOT NULL, team_id INTEGER, FOREIGN KEY(team_id) REFERENCES teams(id) ON DELETE SET NULL)')
    cursor.execute('CREATE TABLE IF NOT EXISTS tournaments (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, team_count INTEGER, status TEXT DEFAULT "Активен", mvp TEXT DEFAULT NULL, evp TEXT DEFAULT NULL, winner_team TEXT DEFAULT NULL)')
    cursor.execute('CREATE TABLE IF NOT EXISTS tournament_teams (tournament_id INTEGER, team_id INTEGER, PRIMARY KEY(tournament_id, team_id))')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS matches (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tournament_id INTEGER, team1_id INTEGER, team2_id INTEGER,
            match_type TEXT, score TEXT, winner_id INTEGER, stage TEXT,
            FOREIGN KEY(tournament_id) REFERENCES tournaments(id) ON DELETE CASCADE,
            FOREIGN KEY(team1_id) REFERENCES teams(id), FOREIGN KEY(team2_id) REFERENCES teams(id)
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS match_maps (
            id INTEGER PRIMARY KEY AUTOINCREMENT, match_id INTEGER, map_name TEXT, map_order INTEGER,
            team1_score INTEGER, team2_score INTEGER, winner_id INTEGER,
            FOREIGN KEY(match_id) REFERENCES matches(id) ON DELETE CASCADE
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS match_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT, map_id INTEGER, player_id INTEGER, kills INTEGER DEFAULT 0, deaths INTEGER DEFAULT 0,
            FOREIGN KEY(map_id) REFERENCES match_maps(id) ON DELETE CASCADE, FOREIGN KEY(player_id) REFERENCES players(id) ON DELETE CASCADE
        )
    ''')

    cursor.execute('CREATE TABLE IF NOT EXISTS news (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT)')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS future_matches (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tournament_id INTEGER, team1_id INTEGER, team2_id INTEGER, match_type TEXT, stage TEXT,
            FOREIGN KEY(tournament_id) REFERENCES tournaments(id) ON DELETE CASCADE,
            FOREIGN KEY(team1_id) REFERENCES teams(id), FOREIGN KEY(team2_id) REFERENCES teams(id)
        )
    ''')
    
    conn.commit()
    conn.close()

@app.route('/')
def index():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM teams")
    teams_list = cursor.fetchall()
    
    teams = []
    for t in teams_list:
        cursor.execute("SELECT COUNT(DISTINCT match_id) as wins FROM match_maps WHERE winner_id = ?", (t['id'],))
        wins_row = cursor.fetchone()
        wins = wins_row['wins'] if wins_row and wins_row['wins'] is not None else 0
        
        cursor.execute("SELECT COUNT(DISTINCT id) as total FROM matches WHERE (team1_id = ? OR team2_id = ?)", (t['id'], t['id']))
        total_row = cursor.fetchone()
        total = total_row['total'] if total_row and total_row['total'] is not None else 0
        
        teams.append({"id": t['id'], "name": t['name'], "matches_count": total, "wins": wins})
        
    cursor.execute("SELECT * FROM tournaments ORDER BY id DESC")
    tournaments = cursor.fetchall()
    cursor.execute("SELECT * FROM news ORDER BY id DESC")
    news_list = cursor.fetchall()
    conn.close()
    return render_template('index.html', teams=teams, tournaments=tournaments, news_list=news_list)

@app.route('/news/<int:news_id>')
def news_detail(news_id):
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM news WHERE id = ?", (news_id,))
    news = cursor.fetchone()
    conn.close()
    return render_template('news_detail.html', news=news)

@app.route('/tournament/<int:t_id>')
def tournament_card(t_id):
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM tournaments WHERE id = ?", (t_id,))
    tournament = cursor.fetchone()
    cursor.execute('SELECT t.* FROM teams t JOIN tournament_teams tt ON t.id = tt.team_id WHERE tt.tournament_id = ?', (t_id,))
    teams = cursor.fetchall()
    cursor.execute('SELECT m.id, t1.name as t1_name, t2.name as t2_name, m.match_type, m.score, m.stage, w.name as w_name FROM matches m JOIN teams t1 ON m.team1_id = t1.id JOIN teams t2 ON m.team2_id = t2.id JOIN teams w ON m.winner_id = w.id WHERE m.tournament_id = ? ORDER BY m.id DESC', (t_id,))
    matches = cursor.fetchall()
    cursor.execute('SELECT fm.id, t1.name as t1_name, t2.name as t2_name, fm.match_type, fm.stage FROM future_matches fm JOIN teams t1 ON fm.team1_id = t1.id JOIN teams t2 ON fm.team2_id = t2.id WHERE fm.tournament_id = ? ORDER BY fm.id ASC', (t_id,))
    future_matches = cursor.fetchall()
    conn.close()
    return render_template('tournament.html', tournament=tournament, teams=teams, matches=matches, future_matches=future_matches)

@app.route('/team/<int:team_id>')
def team_card(team_id):
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM teams WHERE id = ?", (team_id,))
    team = cursor.fetchone()
    cursor.execute("SELECT * FROM players WHERE team_id = ?", (team_id,))
    players = cursor.fetchall()
    cursor.execute('SELECT m.id, t1.name as t1_name, t2.name as t2_name, m.score, m.match_type FROM matches m JOIN teams t1 ON m.team1_id = t1.id JOIN teams t2 ON m.team2_id = t2.id WHERE m.team1_id = ? OR m.team2_id = ?', (team_id, team_id))
    team_matches = cursor.fetchall()
    conn.close()
    return render_template('team.html', team=team, players=players, matches=team_matches)

@app.route('/player/<int:player_id>')
def player_card(player_id):
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('SELECT p.*, t.name as team_name FROM players p LEFT JOIN teams t ON p.team_id = t.id WHERE p.id = ?', (player_id,))
    player = cursor.fetchone()
    
    cursor.execute('SELECT SUM(kills) as total_kills, SUM(deaths) as total_deaths, COUNT(id) as total_maps FROM match_stats WHERE player_id = ?', (player_id,))
    stats = cursor.fetchone()
    
    total_kills = stats['total_kills'] if stats['total_kills'] else 0
    total_deaths = stats['total_deaths'] if stats['total_deaths'] else 0
    total_maps = stats['total_maps'] if stats['total_maps'] else 0
    
    kd = calculate_kd(total_kills, total_deaths)
    
    # Новая логика расчета AVG показателей на 1 карту
    avg_kills = round(total_kills / total_maps, 2) if total_maps > 0 else 0.0
    avg_deaths = round(total_deaths / total_maps, 2) if total_maps > 0 else 0.0
    
    cursor.execute("SELECT name FROM tournaments WHERE status = 'Завершен' AND mvp = ?", (player['nickname'],))
    mvp_awards = [row['name'] for row in cursor.fetchall()]
    cursor.execute("SELECT name FROM tournaments WHERE status = 'Завершен' AND evp = ?", (player['nickname'],))
    evp_awards = [row['name'] for row in cursor.fetchall()]
    conn.close()
    return render_template('player.html', player=player, total_maps=total_maps, kd=kd, 
                           avg_kills=avg_kills, avg_deaths=avg_deaths, mvp_awards=mvp_awards, evp_awards=evp_awards)

@app.route('/match/<int:match_id>')
def match_card(match_id):
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('SELECT m.*, t1.name as t1_name, t2.name as t2_name, w.name as w_name, tr.name as tournament_name FROM matches m JOIN teams t1 ON m.team1_id = t1.id JOIN teams t2 ON m.team2_id = t2.id JOIN teams w ON m.winner_id = w.id JOIN tournaments tr ON m.tournament_id = tr.id WHERE m.id = ?', (match_id,))
    match = cursor.fetchone()
    cursor.execute("SELECT * FROM match_maps WHERE match_id = ? ORDER BY map_order ASC", (match_id,))
    maps = cursor.fetchall()
    full_maps_data = []
    for m in maps:
        cursor.execute('SELECT p.nickname, ms.kills, ms.deaths, p.team_id FROM match_stats ms JOIN players p ON ms.player_id = p.id WHERE ms.map_id = ?', (m['id'],))
        players_stats = cursor.fetchall()
        t1_p = [dict(p, kd=calculate_kd(p['kills'], p['deaths'])) for p in players_stats if p['team_id'] == match['team1_id']]
        t2_p = [dict(p, kd=calculate_kd(p['kills'], p['deaths'])) for p in players_stats if p['team_id'] == match['team2_id']]
        full_maps_data.append({"map_name": m['map_name'], "team1_score": m['team1_score'], "team2_score": m['team2_score'], "t1_players": t1_p, "t2_players": t2_p})
    conn.close()
    return render_template('match.html', match=match, maps=full_maps_data)

@app.route('/api/get_team_players/<int:t1_id>/<int:t2_id>')
def get_team_players(t1_id, t2_id):
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT id, nickname, team_id FROM players WHERE team_id IN (?, ?)", (t1_id, t2_id))
    players = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return jsonify(players)

@app.route('/admin', methods=['GET', 'POST'])
def admin():
    if not session.get('logged_in'):
        if request.method == 'POST' and request.form.get('action') == 'login':
            if request.form.get('password') == ADMIN_PASSWORD:
                session['logged_in'] = True
                return redirect(url_for('admin'))
            return "Неверный код доступа!", 403
        return render_template('admin.html', logged_in=False)

    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add_news':
            title = request.form.get('news_title', '').strip()
            content = request.form.get('news_content', '').strip()
            if title and content:
                # Фиксация времени публикации строго по МСК
                msc_time = get_moscow_time()
                cursor.execute("INSERT INTO news (title, content, created_at) VALUES (?, ?, ?)", (title, content, msc_time))
                conn.commit()
        elif action == 'add_future_match':
            tour_id = request.form.get('tournament_id')
            stage = request.form.get('stage').strip()
            t1 = request.form.get('team1')
            t2 = request.form.get('team2')
            m_type = request.form.get('match_type')
            if t1 != t2 and tour_id and stage:
                cursor.execute('INSERT INTO future_matches (tournament_id, stage, team1_id, team2_id, match_type) VALUES (?, ?, ?, ?, ?)', (tour_id, stage, t1, t2, m_type))
                conn.commit()
        elif action == 'delete_future_match':
            f_match_id = request.form.get('future_match_id')
            if f_match_id:
                cursor.execute("DELETE FROM future_matches WHERE id = ?", (int(f_match_id),))
                conn.commit()
        elif action == 'add_tournament':
            name = request.form.get('tour_name').strip()
            count = int(request.form.get('team_count', 4))
            selected_teams = request.form.getlist('teams')
            if name and selected_teams:
                cursor.execute("INSERT INTO tournaments (name, team_count) VALUES (?, ?)", (name, count))
                t_id = cursor.lastrowid
                for team_id in selected_teams:
                    cursor.execute("INSERT INTO tournament_teams (tournament_id, team_id) VALUES (?, ?)", (t_id, int(team_id)))
                conn.commit()
        elif action == 'close_tournament':
            t_id = request.form.get('tournament_id')
            winner_name = request.form.get('winner_team_name')
            mvp_id = request.form.get('mvp_player_id')
            evp_id = request.form.get('evp_player_id')
            cursor.execute("SELECT nickname FROM players WHERE id = ?", (mvp_id,))
            mvp_row = cursor.fetchone()
            mvp_nick = mvp_row['nickname'] if mvp_row else 'Не выбран'
            cursor.execute("SELECT nickname FROM players WHERE id = ?", (evp_id,))
            evp_row = cursor.fetchone()
            evp_nick = evp_row['nickname'] if evp_row else 'Не выбран'
            cursor.execute("UPDATE tournaments SET status = 'Завершен', mvp = ?, evp = ?, winner_team = ? WHERE id = ?", (mvp_nick, evp_nick, winner_name, t_id))
            conn.commit()
        elif action == 'add_team':
            name = request.form.get('team_name').strip()
            if name:
                cursor.execute("INSERT INTO teams (name) VALUES (?) ON CONFLICT DO NOTHING", (name,))
                conn.commit()
        elif action == 'add_player':
            nick = request.form.get('nickname').strip()
            t_id = request.form.get('team_id')
            if nick:
                real_tid = None if t_id == 'None' else int(t_id)
                cursor.execute("INSERT INTO players (nickname, team_id) VALUES (?, ?)", (nick, real_tid))
                conn.commit()
        elif action == 'transfer_player':
            p_id = request.form.get('player_id')
            t_id = request.form.get('team_id')
            if p_id:
                real_tid = None if t_id == 'None' else int(t_id)
                cursor.execute("UPDATE players SET team_id = ? WHERE id = ?", (real_tid, int(p_id)))
                conn.commit()
        elif action == 'add_match_complex':
            tour_id = request.form.get('tournament_id')
            t1 = request.form.get('team1')
            t2 = request.form.get('team2')
            m_type = request.form.get('match_type')
            score = f"{request.form.get('score_t1')}:{request.form.get('score_t2')}"
            winner = request.form.get('winner_series')
            stage = request.form.get('stage')
            if t1 != t2 and t1 and t2 and winner:
                cursor.execute('INSERT INTO matches (tournament_id, team1_id, team2_id, match_type, score, winner_id, stage) VALUES (?, ?, ?, ?, ?, ?, ?)', (tour_id, t1, t2, m_type, score, winner, stage))
                match_id = cursor.lastrowid
                maps_data = json.loads(request.form.get('maps_json_data'))
                for index, m_info in enumerate(maps_data):
                    cursor.execute('INSERT INTO match_maps (match_id, map_name, map_order, team1_score, team2_score, winner_id) VALUES (?, ?, ?, ?, ?, ?)', (match_id, m_info['map_name'], index+1, m_info['t1_score'], m_info['t2_score'], m_info['winner_id']))
                    map_id = cursor.lastrowid
                    for p_id, p_stats in m_info['player_stats'].items():
                        cursor.execute('INSERT INTO match_stats (map_id, player_id, kills, deaths) VALUES (?, ?, ?, ?)', (map_id, int(p_id), int(p_stats['k']), int(p_stats['d'])))
                cursor.execute('DELETE FROM future_matches WHERE tournament_id = ? AND ((team1_id = ? AND team2_id = ?) OR (team1_id = ? AND team2_id = ?))', (tour_id, t1, t2, t2, t1))
                conn.commit()
        cursor.close()
        conn.close()
        return redirect(url_for('admin'))
            
    cursor.execute("SELECT * FROM tournaments")
    tournaments = cursor.fetchall()
    cursor.execute("SELECT * FROM teams")
    teams = cursor.fetchall()
    cursor.execute("SELECT * FROM players")
    players = cursor.fetchall()
    cursor.execute('SELECT fm.id, t.name as tour_name, fm.stage, t1.name as t1_name, t2.name as t2_name FROM future_matches fm JOIN tournaments t ON fm.tournament_id = t.id JOIN teams t1 ON fm.team1_id = t1.id JOIN teams t2 ON fm.team2_id = t2.id')
    active_futures = cursor.fetchall()
    conn.close()
    return render_template('admin.html', tournaments=tournaments, teams=teams, players=players, active_futures=active_futures, logged_in=True)

if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
