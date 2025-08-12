import sqlite3
from datetime import datetime, timezone
import threading

class Database:
    def __init__(self, db_path="bot_database.db"):
        self.db_path = db_path
        # ensure DB created
        self._lock = threading.Lock()

    async def create_tables(self):
        with self._lock:
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            c.execute("""
                CREATE TABLE IF NOT EXISTS user_invites (
                    user_id INTEGER,
                    guild_id INTEGER,
                    total_invites INTEGER DEFAULT 0,
                    left_invites INTEGER DEFAULT 0,
                    fake_invites INTEGER DEFAULT 0,
                    bonus_invites INTEGER DEFAULT 0,
                    claimed_invites INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(user_id, guild_id)
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS invite_codes (
                    code TEXT,
                    guild_id INTEGER,
                    inviter_id INTEGER,
                    uses INTEGER DEFAULT 0,
                    max_uses INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(code, guild_id)
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS invite_relationships (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    inviter_id INTEGER,
                    invited_user_id INTEGER,
                    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS giveaways (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    host_id INTEGER,
                    prize TEXT,
                    message_id INTEGER,
                    channel_id INTEGER,
                    winners INTEGER,
                    end_time TEXT,
                    status TEXT DEFAULT 'active',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS guild_settings (
                    guild_id INTEGER PRIMARY KEY,
                    welcome_channel_id INTEGER,
                    staff_log_channel_id INTEGER,
                    mod_log_channel_id INTEGER
                )
            """)
            # Add mod_log_channel_id column if it doesn't exist (for existing databases)
            try:
                c.execute("ALTER TABLE guild_settings ADD COLUMN mod_log_channel_id INTEGER")
            except sqlite3.OperationalError:
                # Column already exists
                pass

            conn.commit()
            conn.close()

    # Invite methods
    async def get_user_invites(self, user_id, guild_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("SELECT total_invites, left_invites, fake_invites, bonus_invites, claimed_invites FROM user_invites WHERE user_id=? AND guild_id=?", (user_id, guild_id))
        row = c.fetchone()
        conn.close()
        if row:
            total, left, fake, bonus, claimed = row
            # Net invites = legitimate invites (total - fake) - left + bonus, but never below 0
            # This shows actual legitimate members currently in the server
            legitimate_invites = total - fake  # Only count non-fake invites
            net = max(0, legitimate_invites - left + bonus)  # Never go below 0
            return {'total': total, 'left': left, 'fake': fake, 'bonus': bonus, 'claimed': claimed, 'net': net}
        return {'total':0,'left':0,'fake':0,'bonus':0,'claimed':0,'net':0}

    async def update_user_invites(self, user_id, guild_id, **kwargs):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO user_invites (user_id, guild_id) VALUES (?, ?)", (user_id, guild_id))
        for k,v in kwargs.items():
            c.execute(f"UPDATE user_invites SET {k} = ? WHERE user_id = ? AND guild_id = ?", (v, user_id, guild_id))
        conn.commit()
        conn.close()

    async def add_invite(self, inviter_id, guild_id, invited_user_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO user_invites (user_id, guild_id) VALUES (?, ?)", (inviter_id, guild_id))
        c.execute("UPDATE user_invites SET total_invites = total_invites + 1 WHERE user_id = ? AND guild_id = ?", (inviter_id, guild_id))
        c.execute("INSERT INTO invite_relationships (guild_id, inviter_id, invited_user_id) VALUES (?, ?, ?)", (guild_id, inviter_id, invited_user_id))
        conn.commit()
        conn.close()

    async def add_fake_invite(self, inviter_id, guild_id, invited_user_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO user_invites (user_id, guild_id) VALUES (?, ?)", (inviter_id, guild_id))
        c.execute("UPDATE user_invites SET fake_invites = fake_invites + 1 WHERE user_id = ? AND guild_id = ?", (inviter_id, guild_id))
        c.execute("INSERT INTO invite_relationships (guild_id, inviter_id, invited_user_id) VALUES (?, ?, ?)", (guild_id, inviter_id, invited_user_id))
        conn.commit()
        conn.close()

    async def handle_member_leave(self, guild_id, left_user_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        # Get the most recent invite relationship for this user
        c.execute("SELECT inviter_id FROM invite_relationships WHERE guild_id = ? AND invited_user_id = ? ORDER BY joined_at DESC LIMIT 1", (guild_id, left_user_id))
        row = c.fetchone()
        if row:
            inviter_id = row[0]
            c.execute("INSERT OR IGNORE INTO user_invites (user_id, guild_id) VALUES (?, ?)", (inviter_id, guild_id))
            c.execute("UPDATE user_invites SET left_invites = left_invites + 1 WHERE user_id = ? AND guild_id = ?", (inviter_id, guild_id))
        conn.commit()
        conn.close()

    async def check_previous_invite_relationship(self, guild_id, inviter_id, invited_user_id):
        """Check if this user was previously invited by this inviter (regardless of who invited them)"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        # Check if this user has ANY previous invite relationship in this guild (indicating they're rejoining)
        c.execute("SELECT COUNT(*) FROM invite_relationships WHERE guild_id = ? AND invited_user_id = ?", (guild_id, invited_user_id))
        count = c.fetchone()[0]
        conn.close()
        return count > 0  # Returns True if this user was previously in the server

    async def add_invite_with_smart_tracking(self, inviter_id, guild_id, invited_user_id, is_fake=False, is_rejoiner=False):
        """Add invite with smart tracking of rejoining members"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()

        # Initialize inviter record
        c.execute("INSERT OR IGNORE INTO user_invites (user_id, guild_id) VALUES (?, ?)", (inviter_id, guild_id))

        if is_fake:
            # Add to fake invites
            c.execute("UPDATE user_invites SET fake_invites = fake_invites + 1 WHERE user_id = ? AND guild_id = ?", (inviter_id, guild_id))
        else:
            # Add to total invites
            c.execute("UPDATE user_invites SET total_invites = total_invites + 1 WHERE user_id = ? AND guild_id = ?", (inviter_id, guild_id))

        # Record the relationship
        c.execute("INSERT INTO invite_relationships (guild_id, inviter_id, invited_user_id) VALUES (?, ?, ?)", (guild_id, inviter_id, invited_user_id))

        conn.commit()
        conn.close()

    async def sync_historical_invites(self, guild_id, invite_data):
        """Sync historical invite data - only adds total invites, fake/left tracking handled by real events"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()

        for invite_code, data in invite_data.items():
            inviter_id = data.get('inviter_id')
            uses = data.get('uses', 0)

            if inviter_id and uses > 0:
                # Initialize user record if doesn't exist
                c.execute("INSERT OR IGNORE INTO user_invites (user_id, guild_id) VALUES (?, ?)", (inviter_id, guild_id))

                # Get current stats
                c.execute("SELECT total_invites FROM user_invites WHERE user_id = ? AND guild_id = ?", (inviter_id, guild_id))
                row = c.fetchone()
                current_total = row[0] or 0

                # Only add historical invites if current total is less than historical uses
                if uses > current_total:
                    # Just sync the total invites from Discord API
                    # Don't estimate fake/left - let real events handle those
                    c.execute("UPDATE user_invites SET total_invites = ? WHERE user_id = ? AND guild_id = ?", (uses, inviter_id, guild_id))

        conn.commit()
        conn.close()

    async def get_invite_leaderboard(self, guild_id, limit=10):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("""
            SELECT user_id, total_invites, left_invites, fake_invites, bonus_invites,
                   ((total_invites - fake_invites) - left_invites + bonus_invites) as net_invites
            FROM user_invites
            WHERE guild_id = ?
            ORDER BY net_invites DESC
            LIMIT ?
        """, (guild_id, limit))
        rows = c.fetchall()
        conn.close()
        return [{'user_id':r[0],'total':r[1],'left':r[2],'fake':r[3],'bonus':r[4],'net':r[5]} for r in rows]

    # Claims management methods
    async def add_claims(self, user_id, guild_id, amount):
        """Add claims to a user"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO user_invites (user_id, guild_id) VALUES (?, ?)", (user_id, guild_id))
        c.execute("UPDATE user_invites SET claimed_invites = claimed_invites + ? WHERE user_id = ? AND guild_id = ?", (amount, user_id, guild_id))
        conn.commit()
        conn.close()

    async def remove_claims(self, user_id, guild_id, amount):
        """Remove claims from a user"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO user_invites (user_id, guild_id) VALUES (?, ?)", (user_id, guild_id))
        c.execute("UPDATE user_invites SET claimed_invites = MAX(0, claimed_invites - ?) WHERE user_id = ? AND guild_id = ?", (amount, user_id, guild_id))
        conn.commit()
        conn.close()

    # Invite codes
    async def upsert_invite_code(self, code, guild_id, inviter_id, uses, max_uses):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO invite_codes (code, guild_id, inviter_id, uses, max_uses) VALUES (?, ?, ?, ?, ?)", (code, guild_id, inviter_id, uses, max_uses))
        conn.commit()
        conn.close()

    async def get_invite_info(self, code, guild_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("SELECT inviter_id, uses, max_uses FROM invite_codes WHERE code = ? AND guild_id = ?", (code, guild_id))
        row = c.fetchone()
        conn.close()
        if row:
            return {'inviter_id': row[0], 'uses': row[1], 'max_uses': row[2]}
        return None

    # Guild settings
    async def set_welcome_channel(self, guild_id, channel_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO guild_settings (guild_id, welcome_channel_id) VALUES (?, ?)", (guild_id, channel_id))
        conn.commit()
        conn.close()

    async def get_welcome_channel(self, guild_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("SELECT welcome_channel_id FROM guild_settings WHERE guild_id = ?", (guild_id,))
        row = c.fetchone()
        conn.close()
        return row[0] if row else None

    async def set_mod_log_channel(self, guild_id, channel_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO guild_settings (guild_id, mod_log_channel_id) VALUES (?, ?)", (guild_id, channel_id))
        conn.commit()
        conn.close()

    async def get_mod_log_channel(self, guild_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("SELECT mod_log_channel_id FROM guild_settings WHERE guild_id = ?", (guild_id,))
        row = c.fetchone()
        conn.close()
        return row[0] if row else None

    async def set_staff_log_channel(self, guild_id, channel_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO guild_settings (guild_id, staff_log_channel_id) VALUES (?, ?)", (guild_id, channel_id))
        conn.commit()
        conn.close()

    async def get_staff_log_channel(self, guild_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("SELECT staff_log_channel_id FROM guild_settings WHERE guild_id = ?", (guild_id,))
        row = c.fetchone()
        conn.close()
        return row[0] if row else None

    # Giveaways
    async def create_giveaway(self, guild_id, host_id, prize, message_id, channel_id, winners, end_time_iso):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("INSERT INTO giveaways (guild_id, host_id, prize, message_id, channel_id, winners, end_time) VALUES (?, ?, ?, ?, ?, ?, ?)", (guild_id, host_id, prize, message_id, channel_id, winners, end_time_iso))
        gid = c.lastrowid
        conn.commit()
        conn.close()
        return gid

    async def get_giveaway(self, giveaway_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("SELECT id, guild_id, host_id, prize, message_id, channel_id, winners, end_time, status FROM giveaways WHERE id = ?", (giveaway_id,))
        row = c.fetchone()
        conn.close()
        if row:
            return {'id':row[0],'guild_id':row[1],'host_id':row[2],'prize':row[3],'message_id':row[4],'channel_id':row[5],'winners':row[6],'end_time':row[7],'status':row[8]}
        return None

    async def get_giveaway_by_message(self, message_id):
        """Get giveaway by message ID for real-time tracking"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("SELECT id, guild_id, host_id, prize, message_id, channel_id, winners, end_time, status FROM giveaways WHERE message_id = ?", (message_id,))
        row = c.fetchone()
        conn.close()
        if row:
            return {'id':row[0],'guild_id':row[1],'host_id':row[2],'prize':row[3],'message_id':row[4],'channel_id':row[5],'winners':row[6],'end_time':row[7],'status':row[8]}
        return None

    async def end_giveaway(self, giveaway_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("UPDATE giveaways SET status = 'ended' WHERE id = ?", (giveaway_id,))
        conn.commit()
        conn.close()

    async def get_active_giveaways(self, guild_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("SELECT id, guild_id, host_id, prize, message_id, channel_id, winners, end_time, status FROM giveaways WHERE guild_id = ? AND status = 'active' ORDER BY created_at DESC", (guild_id,))
        rows = c.fetchall()
        conn.close()
        return [{'id':r[0],'guild_id':r[1],'host_id':r[2],'prize':r[3],'message_id':r[4],'channel_id':r[5],'winners':r[6],'end_time':r[7],'status':r[8]} for r in rows]

    async def get_active_giveaways_all(self):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("SELECT id, guild_id, host_id, prize, message_id, channel_id, winners, end_time, status FROM giveaways WHERE status = 'active' ORDER BY created_at DESC")
        rows = c.fetchall()
        conn.close()
        return [{'id':r[0],'guild_id':r[1],'host_id':r[2],'prize':r[3],'message_id':r[4],'channel_id':r[5],'winners':r[6],'end_time':r[7],'status':r[8]} for r in rows]