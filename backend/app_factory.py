# -*- coding: utf-8 -*-
from __future__ import annotations
import os
from pathlib import Path
from bottle import Bottle, request, response, static_file, redirect
from auth import ensure_users, login
from session_util import current_user, require_login, require_write
from seed import seed_data
from services import pile_gate
from services.policy import policy_bundle

FRONTEND = Path(os.environ.get("TEAPILE_FRONTEND") or str(Path(__file__).resolve().parents[1] / "frontend"))
PAGE_SLUGS = ['leaves', 'piles', 'turns', 'climates', 'moistures', 'judges', 'drystores', 'blends']


def create_app() -> Bottle:
    ensure_users()
    seed_data()
    app = Bottle()

    @app.get("/login")
    def login_page():
        return static_file("login.html", root=str(FRONTEND))

    @app.post("/api/login")
    def api_login():
        body = request.json or {}
        token = login(str(body.get("username") or ""), str(body.get("password") or ""))
        if not token:
            response.status = 401
            return {"error": "用户名或密码错误"}
        response.set_cookie("teapile_session", token, path="/", httponly=True)
        from auth import user_of
        return {"ok": True, "user": user_of(token), "token": token}

    @app.post("/api/logout")
    def api_logout():
        response.delete_cookie("teapile_session", path="/")
        return {"ok": True}

    @app.get("/api/me")
    def api_me():
        return {"user": require_login()}

    @app.get("/api/policy")
    def api_policy():
        require_login()
        return policy_bundle()

    @app.get("/api/gate/snapshot")
    def api_snapshot():
        require_login()
        return pile_gate.snapshot(request.query.get("pile_no") or "")

    @app.get("/api/gate/triage")
    def api_triage():
        require_login()
        return pile_gate.triage()

    @app.get("/api/gate/board")
    def api_board():
        require_login()
        return pile_gate.board()


    @app.get("/api/leaves")
    def api_list_leaves():
        require_login()
        from services import leaf_svc as svc
        return {"items": svc.list_items()}

    @app.get("/api/leaves/summary")
    def api_sum_leaves():
        require_login()
        from services import leaf_svc as svc
        return svc.summarize()

    @app.post("/api/leaves")
    def api_create_leaves():
        u = require_write()
        from services import leaf_svc as svc
        body = request.json or {}
        try:
            item = svc.create_item(body, u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.post("/api/leaves/<item_id:int>/status")
    def api_status_leaves(item_id):
        u = require_write()
        from services import leaf_svc as svc
        body = request.json or {}
        try:
            item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.get("/api/piles")
    def api_list_piles():
        require_login()
        from services import pile_svc as svc
        return {"items": svc.list_items()}

    @app.get("/api/piles/summary")
    def api_sum_piles():
        require_login()
        from services import pile_svc as svc
        return svc.summarize()

    @app.post("/api/piles")
    def api_create_piles():
        u = require_write()
        from services import pile_svc as svc
        body = request.json or {}
        try:
            item = svc.create_item(body, u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.post("/api/piles/<item_id:int>/status")
    def api_status_piles(item_id):
        u = require_write()
        from services import pile_svc as svc
        body = request.json or {}
        try:
            item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.get("/api/turns")
    def api_list_turns():
        require_login()
        from services import turn_svc as svc
        return {"items": svc.list_items()}

    @app.get("/api/turns/summary")
    def api_sum_turns():
        require_login()
        from services import turn_svc as svc
        return svc.summarize()

    @app.post("/api/turns")
    def api_create_turns():
        u = require_write()
        from services import turn_svc as svc
        body = request.json or {}
        try:
            item = svc.create_item(body, u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.post("/api/turns/<item_id:int>/status")
    def api_status_turns(item_id):
        u = require_write()
        from services import turn_svc as svc
        body = request.json or {}
        try:
            item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.get("/api/climates")
    def api_list_climates():
        require_login()
        from services import climate_svc as svc
        return {"items": svc.list_items()}

    @app.get("/api/climates/summary")
    def api_sum_climates():
        require_login()
        from services import climate_svc as svc
        return svc.summarize()

    @app.post("/api/climates")
    def api_create_climates():
        u = require_write()
        from services import climate_svc as svc
        body = request.json or {}
        try:
            item = svc.create_item(body, u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.post("/api/climates/<item_id:int>/status")
    def api_status_climates(item_id):
        u = require_write()
        from services import climate_svc as svc
        body = request.json or {}
        try:
            item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.get("/api/moistures")
    def api_list_moistures():
        require_login()
        from services import moisture_svc as svc
        return {"items": svc.list_items()}

    @app.get("/api/moistures/summary")
    def api_sum_moistures():
        require_login()
        from services import moisture_svc as svc
        return svc.summarize()

    @app.post("/api/moistures")
    def api_create_moistures():
        u = require_write()
        from services import moisture_svc as svc
        body = request.json or {}
        try:
            item = svc.create_item(body, u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.post("/api/moistures/<item_id:int>/status")
    def api_status_moistures(item_id):
        u = require_write()
        from services import moisture_svc as svc
        body = request.json or {}
        try:
            item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.get("/api/judges")
    def api_list_judges():
        require_login()
        from services import judge_svc as svc
        return {"items": svc.list_items()}

    @app.get("/api/judges/summary")
    def api_sum_judges():
        require_login()
        from services import judge_svc as svc
        return svc.summarize()

    @app.post("/api/judges")
    def api_create_judges():
        u = require_write()
        from services import judge_svc as svc
        body = request.json or {}
        try:
            item = svc.create_item(body, u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.post("/api/judges/<item_id:int>/status")
    def api_status_judges(item_id):
        u = require_write()
        from services import judge_svc as svc
        body = request.json or {}
        try:
            item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.get("/api/drystores")
    def api_list_drystores():
        require_login()
        from services import store_svc as svc
        return {"items": svc.list_items()}

    @app.get("/api/drystores/eligible")
    def api_eligible_drystores():
        """干仓页只读本轨：终点已达集合，未达批不在内。"""
        require_login()
        from services import store_svc as svc
        return {"eligible_pile_nos": sorted(svc.eligible_pile_nos())}

    @app.get("/api/judges/endpoint-light")
    def api_judge_endpoint_light():
        """发酵终点对干仓席的对账灯：可按 pile_no 查单批，缺省返回整板。"""
        require_login()
        from services import judge_svc as svc
        pile_no = request.query.get("pile_no") or ""
        if pile_no:
            return svc.endpoint_light(pile_no)
        return svc.dry_store_lights()

    @app.get("/api/drystores/summary")
    def api_sum_drystores():
        require_login()
        from services import store_svc as svc
        return svc.summarize()

    @app.post("/api/drystores")
    def api_create_drystores():
        u = require_write()
        from services import store_svc as svc
        body = request.json or {}
        try:
            item = svc.create_item(body, u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.post("/api/drystores/<item_id:int>/status")
    def api_status_drystores(item_id):
        u = require_write()
        from services import store_svc as svc
        body = request.json or {}
        try:
            item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.get("/api/blends")
    def api_list_blends():
        require_login()
        from services import blend_svc as svc
        return {"items": svc.list_items()}

    @app.get("/api/blends/summary")
    def api_sum_blends():
        require_login()
        from services import blend_svc as svc
        return svc.summarize()

    @app.post("/api/blends")
    def api_create_blends():
        u = require_write()
        from services import blend_svc as svc
        body = request.json or {}
        try:
            item = svc.create_item(body, u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}

    @app.post("/api/blends/<item_id:int>/status")
    def api_status_blends(item_id):
        u = require_write()
        from services import blend_svc as svc
        body = request.json or {}
        try:
            item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
        except ValueError as e:
            response.status = 400
            return {"error": str(e)}
        return {"item": item}


    @app.get("/static/<filepath:path>")
    def static_files(filepath):
        return static_file(filepath, root=str(FRONTEND))

    @app.get("/")
    def home():
        if not current_user():
            return redirect("/login")
        return redirect("/leaves.html")

    def _bind_page(slug: str):
        @app.get(f"/{slug}.html")
        def _page(slug=slug):
            if not current_user():
                return redirect("/login")
            return static_file(f"{slug}.html", root=str(FRONTEND))
        return _page

    for s in PAGE_SLUGS:
        _bind_page(s)

    return app
