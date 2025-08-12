# Discord Invite Tracking Bot

## Overview

This is a Discord bot built with Python and discord.py that provides comprehensive invite tracking, giveaway management, staff administration, and server management tools for Discord servers. The bot has been enhanced to fix giveaway entry tracking, provide immediate results, and ping winners before sending the congratulations embed.

## User Preferences

Preferred communication style: Simple, everyday language.

## System Architecture

### Backend Architecture
- **Language**: Python 3.x with discord.py framework
- **Architecture Pattern**: Cog-based modular design with event-driven invite tracking and real-time giveaway monitoring
- **Bot Framework**: Discord.py with full intents for comprehensive server monitoring
- **Database Layer**: Custom SQLite wrapper class with threading locks for data consistency
- **Deployment**: Flask-based keep-alive server for hosting on platforms like Replit

### Core Design Decisions

**Enhanced Event-Driven Invite Tracking**: The bot maintains an invite cache that tracks Discord invite usage by comparing invite statistics before and after member joins. Enhanced with intelligent fake invite detection that identifies self-invites, new accounts (<7 days), and rejoiners. Historical invite data can be synced to track all-time invites even before bot installation.

**Real-Time Giveaway Entry Tracking**: Added real-time tracking of giveaway entries using on_raw_reaction_add and on_raw_reaction_remove listeners. The bot maintains a giveaway_entries dictionary that tracks entries per message and updates the giveaway embed immediately when users join or leave.

**Immediate Giveaway Results**: Enhanced the giveaway system to end giveaways immediately upon expiration (checking every 30 seconds instead of 2 minutes) and ping winners before sending the congratulations embed, matching the exact format from the provided image.

**Unified Cog System**: All bot functionality is organized into a single comprehensive cog (InviteBot) that handles invite tracking, giveaways, staff management, and server administration. This design promotes code reuse and consistent event handling across features.

**Threaded Database Access**: The Database class uses threading locks to ensure data consistency when multiple operations access SQLite concurrently. This prevents race conditions during high-activity periods.

**Configuration-Driven UI**: Colors, emojis, and message templates are centralized in configuration dictionaries, allowing easy theming and consistent visual presentation across all bot interactions.

### Database Schema
- **user_invites**: Composite primary key (user_id, guild_id) tracking total invites, left invites, fake invites, bonus invites, and claimed invites
- **invite_codes**: Primary key (code, guild_id) storing invite metadata including inviter, usage counts, and creation timestamps  
- **invite_relationships**: Auto-incrementing primary key tracking the relationship between inviters and invited users with join timestamps
- **giveaways**: Auto-incrementing primary key managing giveaway lifecycle, participant data, and winner selection with real-time entry tracking
- **guild_settings**: Guild configuration including welcome_channel_id, staff_log_channel_id, and mod_log_channel_id for comprehensive server management

### Command Architecture
The bot implements slash commands as the primary user interface:

**Invite Management**: `/invites`, `/claimcheck`, `/addclaims`, `/removeclaims`, `/leaderboard`, `/syncinvites`
**Staff Tools**: `/promote`, `/demote`, `/setstafflog`, staff logging configuration
**Giveaway System**: `/gcreate`, `/glist`, `/gend`, `/greroll`, `/ping` with automated management, real-time entry tracking, immediate results, and winner pinging
**Server Administration**: `/setwelcome`, `/setmodlogs` with comprehensive audit logging for channel updates, member leaves, and message deletions
**Moderation Logging**: Real-time logging of channel updates, member departures, and message deletions with exact Discord-style formatting

### Background Task System
The bot uses discord.py's task system for automated operations like giveaway monitoring (every 30 seconds for immediate response) and invite cache maintenance, ensuring consistent background processing without blocking user interactions.

## External Dependencies

### Core Libraries
- **discord.py (>=2.3.0)**: Main Discord API wrapper providing bot functionality, slash commands, and event handling
- **Flask (>=2.0.0)**: Lightweight web server for keep-alive functionality on hosting platforms

### Database
- **SQLite**: Embedded database using Python's built-in sqlite3 module for data persistence without external database requirements

### Hosting Integration
- **Replit Keep-Alive**: Flask server running on port 5000 to maintain bot uptime on cloud hosting platforms that require HTTP endpoints

### Discord API Integration
- **Full Intents**: Bot requires all Discord intents for comprehensive server monitoring including member events, message events, and guild management
- **Invite API**: Direct integration with Discord's invite system for real-time invite tracking and usage monitoring
- **Raw Event Listeners**: Uses raw reaction events for immediate giveaway entry tracking

## Recent Changes

### Giveaway System Fixes (August 11, 2025)
- **Fixed Entry Tracking**: Added real-time tracking using on_raw_reaction_add/remove listeners that immediately update entry counts
- **Immediate Results**: Changed giveaway checking from 1 minute to 30 seconds for faster response time
- **Winner Pinging**: Added separate ping message before the congratulations embed to match the exact format from the provided image
- **Preserved All Commands**: Maintained all existing commands and functionality without any removals or changes to themes/colors

The giveaway system now properly tracks entries in real-time, shows immediate results when giveaways end, and pings winners before sending the embed message while preserving all existing bot functionality.