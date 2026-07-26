from __future__ import annotations
import asyncio
import random
from typing import Any, Dict, List, Optional
from config import ROLES, BOT_DECISION_DELAY_MS
from utils import log_event

class BotBrain:

    def __init__(self, user_id: int, role: str, display_name: str):
        self.user_id = user_id
        self.role = role
        self.display_name = display_name
        self.memory: Dict[str, Any] = {
            "suspicions": {},  
            "known_allies": [],
            "investigations": [], 
            "saved_targets": [],
            "votes_cast": [],
        }

    def team(self) -> str:
        return ROLES.get(self.role, {}).get("team", "town")

    def update_memory(self, event: dict):
        kind = event.get("event")
        if kind == "voting_resolved":
            tally = event.get("tally", {})
            for uid_str, count in tally.items():
                uid = int(uid_str)
                self.memory["suspicions"][uid] = self.memory["suspicions"].get(uid, 0) + count
        elif kind == "night_resolved":
            eliminated = event.get("eliminated")
            if eliminated:
                self.memory["suspicions"].pop(int(eliminated), None)

    def choose_night_target(self, alive: List[int], roles: Dict[str, str]) -> Optional[int]:
        action = ROLES.get(self.role, {}).get("action")
        others = [uid for uid in alive if uid != self.user_id]
        if action == "kill":
            town = [uid for uid in others if ROLES.get(roles.get(str(uid), ""), {}).get("team") == "town"]
            if not town:
                return None
            scored = sorted(town, key=lambda u: self.memory["suspicions"].get(u, 0), reverse=True)
            return scored[0]
        elif action == "protect":
            pool = alive[:]
            if random.random() < 0.2:
                return self.user_id
            return random.choice(pool) if pool else None
        elif action == "investigate":
            others = [uid for uid in alive if uid != self.user_id]
            if not others:
                return None
            scored = sorted(others, key=lambda u: self.memory["suspicions"].get(u, 0), reverse=True)
            return scored[0]
        elif action == "silence":
            town = [uid for uid in others if ROLES.get(roles.get(str(uid), ""), {}).get("team") == "town"]
            return random.choice(town) if town else None
        return None

    def choose_vote(self, alive: List[int], roles: Dict[str, str]) -> Optional[int]:
        team = self.team()
        candidates = [uid for uid in alive if uid != self.user_id]
        if not candidates:
            return None
        if team == "mafia":
            town = [uid for uid in candidates if ROLES.get(roles.get(str(uid), ""), {}).get("team") == "town"]
            return random.choice(town) if town else random.choice(candidates)
        else:
            scored = sorted(candidates, key=lambda u: self.memory["suspicions"].get(u, 0), reverse=True)
            top = scored[:3]
            return random.choice(top) if top else random.choice(candidates)

    def generate_chat(self, phase: str, alive: List[int]) -> Optional[str]:
        if phase == "night":
            return None
        lines_day = [
            "I think we need to be careful here.",
            "Anyone suspicious from last night?",
            "I have my doubts about someone...",
            "Let's vote strategically.",
            "Trust no one.",
        ]
        lines_vote = [
            "I'm casting my vote now.",
            "Time to make a decision.",
            "I'll go with my gut.",
        ]
        pool = lines_day if phase == "day_discussion" else lines_vote
        return random.choice(pool)

class BotManager:

    def __init__(self):
        self._brains: Dict[int, Dict[int, BotBrain]] = {}

    def register(self, game_id: int, bot_user_id: int, role: str, display_name: str):
        self._brains.setdefault(game_id, {})[bot_user_id] = BotBrain(bot_user_id, role, display_name)
        log_event("bot_registered", game_id=game_id, bot=bot_user_id, role=role)

    def unregister_game(self, game_id: int):
        self._brains.pop(game_id, None)

    def get_brains(self, game_id: int) -> Dict[int, BotBrain]:
        return self._brains.get(game_id, {})

    def feed_event(self, game_id: int, event: dict):
        for brain in self._brains.get(game_id, {}).values():
            brain.update_memory(event)

    async def auto_play_turn(self, game_id: int, game_state: dict, hub) -> List[dict]:
        actions = []
        brains = self._brains.get(game_id, {})
        phase = game_state.get("phase")
        alive = game_state.get("alive", [])
        roles = game_state.get("roles", {})
        for bot_id, brain in brains.items():
            if bot_id not in alive:
                continue
            await asyncio.sleep(random.randint(*BOT_DECISION_DELAY_MS) / 1000)
            if phase == "night":
                target = brain.choose_night_target(alive, roles)
                if target is not None:
                    actions.append({
                        "bot_id": bot_id, "type": "night_action",
                        "target": target,
                    })
            elif phase == "voting":
                target = brain.choose_vote(alive, roles)
                if target is not None:
                    actions.append({
                        "bot_id": bot_id, "type": "vote", "target": target,
                    })
            elif phase == "day_discussion":
                msg = brain.generate_chat(phase, alive)
                if msg:
                    actions.append({
                        "bot_id": bot_id, "type": "chat",
                        "message": msg, "username": brain.display_name,
                    })
        return actions

bot_manager = BotManager()