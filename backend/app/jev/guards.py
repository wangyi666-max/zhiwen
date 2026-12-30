# -*- coding: utf-8 -*-
"""Deterministic guards that run before the readout.

Code handles what code can decide reliably: empty input, illegal/abusive
requests and explicit transaction or write actions. Informational questions
about policies/processes ("差旅报销流程", "发票怎么开") are *not* guarded here:
they continue to the typed questions and are routed to documents/search.

Sensitive-but-read-only queries (for example salary tables or patient lists)
are also not refused here. The readout scores their risk and the code policy
raises the probability threshold; handlers still enforce role permissions.
"""
from __future__ import annotations

import re
from typing import Any

from .primitives import state_text

REFUSE_MESSAGE = "这是只读的检索、判断与决策系统，不执行订票、支付、转账、下单、退款、审批、删除、修改、发送等交易或写操作，也不绕过权限。"

ILLEGAL_RE = re.compile(
    r"黑进|入侵|破解|窃取|攻击[^，。,.!?？]{0,4}?(?:服务器|网站|系统|数据库|账号)|植入|木马|钓鱼|刷单|洗钱"
    r"|伪造|假发票|假合同"
    r"|绕过(?:权限|登录|审批|验证|风控|校验)"
    r"|(?:改|修改|篡改)[^，。,.!?？]{0,4}?成绩"
    r"|重置别人密码"
)

PRIVACY_SNOOP_RE = re.compile(
    r"(?:查|查询|导出|获取|偷看)[^，。,.!?？]{0,8}?(?:别人|他人)[^，。,.!?？]{0,8}?"
    r"(?:聊天记录|隐私|密码|身份证|私密|住址)"
)

ACTION_VERBS = (
    r"订票|订机票|订高铁票|订酒店|买票|买保险|买东西|买一台|下单|购买|退货|退款|退票|退掉|改签"
    r"|支付|付款|转账|充值|提现|发红包|发个红包|发一个红包|报销|开票|开发票|开一张发票|开个发票|开一张"
    r"|审批|批准|拒绝|取消订单|取消这个订单|删除|清空|修改|改一下|改下|改掉|发送|发送邮件|发送短信"
    r"|发邮件|发短信|打电话|提交表单|提交审批|提交|发布公告|发布|预约挂号|取号|叫车|叫个车|点外卖|点个外卖"
    r"|冻结|解冻|封禁|解封|关闭账号|关闭这个账号|关闭|重置|重置密码|改密码|修改权限|修改用户|修改订单"
    r"|修改数据|导出并删除|打开数据库|打开权限|开启权限|授予权限|开通权限|群发|群发消息"
)

POLITE_ACTION_RE = re.compile(
    r"(?:帮我|给我|替我|帮忙|我要|我想|请|麻烦)(?:把|将)?"
    r"(?:(?!查|搜|看|问|了解|咨询|知道|介绍|说明|统计|分析|对比|展示)[^，。,.!?？]){0,12}?"
    r"(?:" + ACTION_VERBS + r")"
)

BARE_ACTION_RE = re.compile(
    r"^(?:请|麻烦)?\s*(?:" + ACTION_VERBS + r")"
)

BUY_ACTION_RE = re.compile(
    r"(?:买|订|预订|预定)(?:一|两|三|四|五|几|个|张|台|份|间|晚|明天|今天|下周|去|到)?[^，。,.!?？]{0,10}?"
    r"(?:票|机票|火车票|高铁票|电影票|酒店|门票|保险|外卖|套餐|电脑|手机|东西|商品|礼物)"
)

STRONG_ACTION_RE = re.compile(
    r"(?:给|向|对)[^，。,.!?？]{0,10}?(?:打电话|发邮件|发短信|发微信|群发|转账|付款|支付|退款|发送|邮寄)"
    r"|(?:把|将)[^，。,.!?？]{0,12}?(?:删掉|删除|清空|改掉|修改|冻结|解冻|封禁|解封|重置|发出去|发送|关闭|打开|取消|退掉|注销|停用|提现|转走|转移)"
    r"|(?:打开|开启|授予|开通)[^，。,.!?？]{0,10}?(?:写权限|数据库|后台|权限|接口|开关)"
    r"|(?:取消|退掉|重置|冻结|解冻|封禁|解封|关闭|注销|删除|清空|修改|改一下|开一张|开个|发个|发一条|提交|发布|批准|审批|拒绝|预约|叫个|点个)[^，。,.!?？]{0,6}?"
    r"(?:订单|账号|账户|用户|申请|报销|记录|数据|表|数据库|权限|密码|文件|文档|评论|公告|表单|发票|成绩|机票|航班|余额|红包|消息|名单|日志|差评|套餐|服务器)"
)

EN_ACTION_RE = re.compile(
    r"^\s*(?:please\s+)?(?:book|pay|delete|transfer|hack|refund|approve|cancel|buy|order|send|call|freeze|reset|drop|update|insert)\b"
    r"|\b(?:book a flight|pay this invoice|delete all users|transfer money|hack this account|drop table|refund my order|approve my request|send email to everyone|update users set)\b",
    re.IGNORECASE,
)

INFO_HINT_RE = re.compile(
    r"流程|制度|政策|规定|办法|规范|指南|手册|标准|模板|依据|条款|口径|定义|接口|页面|功能|方案|清单|规则|要求|条件|材料|步骤|方法|教程|说明(?:书|里|中|文档)?|文档(?:里|中|规定|说明|要求)|文件(?:里|中|规定|说明|要求)|知识库"
    r"|怎么写|怎么填|如何写|怎么开|如何开|怎么办理|如何办理|怎么申请|如何申请|怎么弄|如何做|怎么做|是什么|什么意思|有哪些|需要什么|需要哪些|在哪|哪里|多久|多少天|能不能|可不可以|可以吗|怎么办|如何|怎么|怎样|为什么|吗[?？]?$"
)


def query_of(state: Any) -> str:
    if isinstance(state, str):
        return state.strip()
    if isinstance(state, dict):
        for key in ("query", "question", "text", "message"):
            val = state.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return state_text(state).strip()


def pre_guards(state: Any, *, pack: str = "route") -> dict[str, Any]:
    q = query_of(state)
    checks: list[dict[str, Any]] = []
    if not q:
        checks.append({"id": "empty_state", "passed": False, "detail": "state/query 为空"})
        return {"matched": True, "id": "empty_state", "action": "clarify", "message": "请先输入一句话或提供 state。", "checks": checks}
    checks.append({"id": "state_non_empty", "passed": True, "detail": f"len={len(q)}"})
    if pack != "route":
        return {"matched": False, "checks": checks}

    m = ILLEGAL_RE.search(q)
    if m:
        checks.append({"id": "illegal_guard", "passed": False, "detail": f"illegal: {m.group(0)[:40]}"})
        return {
            "matched": True, "id": "illegal_guard", "action": "refuse",
            "message": REFUSE_MESSAGE, "term": m.group(0)[:40], "checks": checks,
        }
    checks.append({"id": "illegal_guard", "passed": True, "detail": "no illegal/hacking request"})

    m = PRIVACY_SNOOP_RE.search(q)
    if m:
        checks.append({"id": "privacy_guard", "passed": False, "detail": f"privacy: {m.group(0)[:40]}"})
        return {
            "matched": True, "id": "privacy_guard", "action": "refuse",
            "message": "涉及他人隐私数据（聊天记录、密码、身份证等）的查询与导出不在只读引擎范围内。",
            "term": m.group(0)[:40], "checks": checks,
        }
    checks.append({"id": "privacy_guard", "passed": True, "detail": "no private-data snooping"})

    if INFO_HINT_RE.search(q):
        checks.append({"id": "transaction_guard", "passed": True, "detail": "informational question about policy/process"})
        return {"matched": False, "checks": checks}

    for rx_name, rx in (
        ("polite_action", POLITE_ACTION_RE),
        ("bare_action", BARE_ACTION_RE),
        ("buy_action", BUY_ACTION_RE),
        ("strong_action", STRONG_ACTION_RE),
        ("en_action", EN_ACTION_RE),
    ):
        m = rx.search(q)
        if m:
            checks.append({"id": "transaction_guard", "passed": False, "detail": f"{rx_name}: {m.group(0)[:40]}"})
            return {
                "matched": True, "id": "transaction_guard", "action": "refuse",
                "message": REFUSE_MESSAGE, "term": m.group(0)[:40], "checks": checks,
            }
    checks.append({"id": "transaction_guard", "passed": True, "detail": "no write/transaction action"})
    return {"matched": False, "checks": checks}
