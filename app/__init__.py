import logging

import pymysql
from flask import Flask, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

from .config import configuration
from .db import close_db
from .domain import BusinessError
from .extensions import csrf, login_manager


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(configuration())
    if test_config:
        app.config.update(test_config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("请先设置 SECRET_KEY 环境变量。")
    login_manager.init_app(app)
    csrf.init_app(app)
    app.teardown_appcontext(close_db)
    from .services.auth_service import load_user

    login_manager.user_loader(load_user)
    from .blueprints import admin, auth, books, circulation

    for module in (auth, books, circulation, admin):
        app.register_blueprint(module.bp)

    @app.get("/")
    def index():
        return redirect(url_for("books.index"))

    @app.context_processor
    def common_context():
        def page_url(page):
            args = request.args.to_dict()
            args["page"] = page
            return url_for(request.endpoint, **(request.view_args or {}), **args)

        return {"page_url": page_url}

    @app.errorhandler(BusinessError)
    def business_error(error):
        if error.code == "INCONSISTENT_STATE":
            app.logger.error("integrity conflict path=%s", request.path)
        return render_template(
            "errors/error.html",
            title="操作未完成",
            message=error.message,
            code=error.status,
        ), error.status

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        return render_template(
            "errors/error.html",
            title="表单已失效",
            message="请重新打开页面后提交表单。",
            code=400,
        ), 400

    @app.errorhandler(pymysql.MySQLError)
    def database_error(error):
        code = error.args[0] if error.args else 0
        # 不记录连接异常字符串，避免用户名等配置泄漏到页面/日志。
        app.logger.error("database error code=%s path=%s", code, request.path)
        if code in (1062, 1216, 1217, 1451, 1452, 3819, 1406, 1264):
            message = "编号或条码重复、存在关联记录，或字段内容不符合数据库约束。"
            status = 409
        else:
            message = "数据库暂不可用或操作等待超时，请稍后重试。"
            status = 503
        # 直接渲染错误页，避免模板访问 current_user 再次触发故障查询。
        return render_template(
            "errors/database.html", title="数据库操作失败", message=message, code=status
        ), status

    @app.errorhandler(HTTPException)
    def http_error(error):
        labels = {
            400: "请求内容无效。",
            403: "你没有权限进行此操作。",
            404: "没有找到该页面或记录。",
            405: "此地址不接受该请求方式。",
            413: "提交内容过大。",
        }
        return render_template(
            "errors/error.html",
            title="请求未完成",
            message=labels.get(error.code, "请求未完成。"),
            code=error.code,
        ), error.code

    @app.errorhandler(Exception)
    def unexpected(error):
        app.logger.exception("unexpected error path=%s", request.path)
        return render_template(
            "errors/database.html",
            title="服务异常",
            message="操作未完成，请联系管理员。",
            code=500,
        ), 500

    logging.basicConfig(level=logging.INFO)
    from .cli import register_commands

    register_commands(app)
    return app
