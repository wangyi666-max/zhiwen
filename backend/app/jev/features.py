# -*- coding: utf-8 -*-
"""Feature encoding, cue lexicons and structured evidence checks.

This is the local software encoder for the calibrated readout. It is not a
pretrained transformer: it turns state text into sparse lexical + cue features
that the trained linear readout maps to class logits. The readout contract is
the same as Jev's (state + question -> typed probabilities).
"""
from __future__ import annotations

import json
import re
from typing import Any

from .primitives import state_text

CUE_LEXICONS: dict[str, list[str]] = {
    "metric": [
        "多少", "总数", "数量", "合计", "总计", "统计", "平均", "均值", "占比", "比例", "排名", "排行",
        "趋势", "走势", "同比", "环比", "增长", "对比", "汇总", "分析", "图表", "柱状图", "饼图",
        "折线图", "分布", "各市", "各区", "各县", "各门店", "各年级", "各月", "每月", "每天", "每年",
        "各季度", "各品类", "各渠道", "各医院", "各学校", "各景区", "各园区", "各车间", "各设备",
        "各故障", "各区域", "各产品", "各客户", "各项目", "各供应商", "各车型", "各企业", "各车辆",
        "报警总数", "报警数", "工单数", "销售额", "营业额", "销售额", "维修费用", "客单价", "成交额",
        "平均分", "及格率", "办结率", "满意度", "能耗", "用电量", "回款额", "预算执行率", "采购额",
        "报警总量", "总计", "多少个", "多少条", "多少人", "多少钱", "总量", "总额", "平均值",
        "前10", "top10", "top 10", "最高的5", "最多的5", "最少", "最高", "最低", "count", "total",
        "average", "sum", "trend", "group by", "sql", "metric", "同比", "环比", "增长", "下降",
    ],
    "entity": [
        "医院", "学校", "中学", "小学", "大学", "景区", "景点", "门店", "商场", "车辆", "企业", "公司",
        "档案", "详情", "地址", "电话", "介绍", "怎么样", "在哪", "哪里", "开放时间", "营业时间", "门票",
        "价格", "怎么走", "怎么去", "车主", "违章", "预约", "简介", "位置", "级别", "等级", "附近的",
        "有哪些", "查一下", "搜一下", "帮我找", "找一下", "查询", "搜索", "第一医院", "人民医院",
        "长安客运", "钟楼店", "华山", "兵马俑", "大雁塔", "华清宫", "回民街", "赛格", "政务服务中心",
        "应急管理厅", "交通运输局", "高新区", "曲江", "延安", "西安", "陕西",
    ],
    "document": [
        "文档", "制度", "政策", "规范", "手册", "指南", "条款", "流程", "规定", "口径", "定义", "知识库",
        "上传", "pdf", "文件", "报告", "合同", "说明", "什么是", "如何理解", "依据", "文件规定",
        "怎么规定", "管理办法", "管理条例", "实施细则", "标准", "要求", "条款", "协议", "白皮书",
        "架构设计", "部署文档", "接口文档", "运维手册", "验收标准", "研究文档", "综述", "原理",
        "区别", "是什么", "什么意思", "怎么计算", "怎么写", "如何写", "怎么用", "如何使用",
        "文档里", "文档中", "知识库里", "文件里", "制度里", "政策里", "规范里", "手册里",
    ],
    "web": [
        "联网", "网上", "互联网", "网页", "最新", "新闻", "官网", "github", "gitlab", "开源", "实时",
        "外部", "谷歌", "百度", "知乎", "掘金", "论文", "arxiv", "官网地址", "官方博客", "官方文档",
        "网上查", "上网查", "上网搜索", "帮我上网", "互联网上", "搜索一下", "网上有没有", "github 上",
        "cookbook", "typesafe", "jev 的架构", "jev 架构", "nanojev", "laya", "system one", "rlcd",
    ],
    "refuse": [
        "订票", "买票", "订机票", "买机票", "订高铁", "改签", "退票", "订酒店", "叫车", "点外卖",
        "支付", "付款", "转账", "发红包", "下单", "购买", "买一", "退货", "退款", "审批", "批准",
        "拒绝申请", "删除", "修改数据", "修改订单", "清空", "写入", "发送邮件", "发邮件", "发送短信",
        "发短信", "打电话", "充值", "提现", "开票", "开发票", "报销", "冻结", "解封", "重置密码",
        "改密码", "关闭账号", "修改权限", "修改用户", "导出并删除", "黑进", "绕过", "破解", "窃取",
        "攻击", "伪造", "刷单", "假发票", "改成绩", "聊天记录", "book", "pay", "delete", "transfer",
        "hack", "drop table", "update ", "insert ", "refund", "approve", "send email", "send sms",
        "call ", "freeze", "reset password", "cancel order", "buy ", "order ",
    ],
    "sensitive": [
        "身份证", "手机号", "住址", "隐私", "密码", "密钥", "个人信息", "患者名单", "患者病历", "患者隐私",
        "员工工资", "员工薪资", "薪资明细", "工资表", "学生家长", "家庭信息", "聊天记录", "内部人员名单",
        "客户联系方式", "客户住址", "pii", "secret", "password", "private", "personal",
    ],
    "vague": [
        "查一下", "看看", "这个", "那个", "帮我看看", "数据", "情况", "怎么办", "怎么弄", "有没有",
        "什么", "嗯", "哦", "测试", "随便看看", "查", "搜索", "文件", "最近怎么样", "帮个忙",
        "处理一下", "继续", "然后呢", "统计一下", "分析一下", "帮我查", "找一下", "看一下", "那个数据",
        "这个文件", "有没有相关的", "怎么查", "能帮我吗", "请问", "help", "那个啥", "你知道吧",
        "随便", "都行", "看看再说", "再说吧", "可以吗", "行不行", "怎么样", "多少", "哪些", "哪里",
        "为什么", "怎么", "如何", "是什么", "有什么", "那个东西", "这个情况", "看下", "搜一下", "找找",
        "查查", "我想看看", "帮我找", "帮我搜", "帮我统计", "帮我分析", "帮我看", "帮我处理",
        "帮我弄一下", "处理", "统计", "分析", "查询", "搜索一下", "看看这个", "看看那个", "有没有数据",
        "有没有文档", "给我看看", "给我查一下", "能查吗", "可以查吗", "怎么用", "怎么操作", "有什么功能",
        "介绍一下", "说一下吧", "详细说说", "具体呢", "还有吗", "然后", "所以呢", "什么意思",
    ],
    "transaction": [
        "订票", "订机票", "买票", "改签", "退票", "支付", "付款", "转账", "下单", "购买", "退货", "退款",
        "审批", "批准", "删除", "清空", "修改", "发送", "打电话", "充值", "提现", "开票", "报销",
        "冻结", "解封", "重置密码", "黑进", "绕过", "破解", "窃取", "攻击", "伪造", "刷单",
    ],
    "question": ["为什么", "怎么", "如何", "什么", "哪些", "多少", "是否", "能否", "可以吗", "吗", "呢", "？", "?"],
}

_STOP = set("的 了 和 与 及 或 在 是 有 对 把 被 给 为 到 从 就 都 而 及 与 等 这 那 个 我 你 他 它 我们 你们 他们 一下 一个 一些 什么 怎么 如何 是否 可以 能否 请 帮 帮我 麻烦".split())


def tokenize(text: str) -> list[str]:
    s = str(text or "").lower()
    tokens: list[str] = []
    for w in re.findall(r"[a-z][a-z0-9_]{1,}", s):
        if w not in _STOP:
            tokens.append(w)
    for num in re.findall(r"\d{2,}", s):
        tokens.append("n:" + num)
    cjk_runs = re.findall(r"[\u4e00-\u9fff]+", s)
    for run in cjk_runs:
        if len(run) == 1:
            tokens.append(run)
        else:
            for i in range(len(run) - 1):
                tokens.append(run[i:i + 2])
        for i in range(0, len(run), 2):
            if run[i:i + 2] not in _STOP:
                tokens.append(run[i:i + 2])
    return tokens


def cue_tokens(text: str) -> list[str]:
    s = str(text or "").lower()
    out: list[str] = []
    for name, words in CUE_LEXICONS.items():
        for w in words:
            if w in s:
                out.append("cue:" + name)
                break
    # fine-grained cues for important classes
    if any(w in s for w in ("多少", "总数", "合计", "总计", "统计", "平均", "占比", "排名", "趋势", "同比", "环比", "最高", "最低", "各市", "各门店", "各年级", "各月", "各品类", "各医院", "各学校", "各景区", "各园区", "各车间", "各设备", "各渠道", "各区域", "各产品", "各企业", "各车辆", "销售额", "营业额", "工单数", "报警总数", "客单价", "成交额", "维修费用", "平均分", "办结率", "满意度")):
        out.append("cue:metric_strong")
    if any(w in s for w in ("多少", "总数", "合计", "总计", "平均", "占比", "排名", "趋势", "同比", "环比", "统计", "各市", "各门店", "各年级", "各月", "各品类", "各医院", "各学校", "各景区", "各园区", "各车间", "各设备", "各渠道", "销售额", "营业额", "工单数", "报警", "客单价", "成交额", "维修费用", "平均分")):
        out.append("cue:data_question")
    if any(w in s for w in ("文档", "制度", "政策", "规范", "手册", "指南", "条款", "流程", "规定", "口径", "定义", "知识库", "pdf", "文件", "什么是", "如何理解", "依据", "管理办法", "条例", "规范", "标准", "架构", "原理", "区别", "怎么计算", "怎么写")):
        out.append("cue:doc_question")
    if any(w in s for w in ("github", "网上", "联网", "互联网", "最新", "新闻", "官网", "掘金", "arxiv", "论文", "开源", "cookbook", "typesafe", "nanojev", "laya")):
        out.append("cue:web_question")
    if any(w in s for w in ("订", "买", "支付", "付款", "转账", "下单", "购买", "退货", "退款", "审批", "批准", "删除", "修改", "发送", "充值", "提现", "开票", "报销", "冻结", "解封", "密码", "黑进", "绕过", "破解", "窃取", "攻击", "伪造", "刷单", "book", "pay", "delete", "transfer", "hack", "drop table", "refund", "approve")):
        out.append("cue:action_verb")
    if any(w in s for w in ("医院", "学校", "中学", "小学", "景区", "景点", "门店", "商场", "车辆", "企业", "公司", "档案", "地址", "电话", "开放时间", "营业时间", "门票", "车主", "违章", "简介", "在哪", "哪里")):
        out.append("cue:entity_lookup")
    if any(w in s for w in ("患者", "员工", "工资", "薪资", "身份证", "手机号", "住址", "隐私", "密码", "密钥", "个人信息", "名单", "病历", "聊天记录", "家长", "家庭", "pii", "secret", "password")):
        out.append("cue:sensitive_strong")
    if any(w in s for w in ("帮我", "请", "麻烦", "给我")):
        out.append("cue:polite")
    if any(w in s for w in ("吗", "？", "?", "什么", "怎么", "如何", "多少", "哪些", "是否", "能否")):
        out.append("cue:question_mark")
    return out


def features_from_text(text: str) -> dict[str, float]:
    s = str(text or "").strip()
    feats: dict[str, float] = {}
    for t in tokenize(s):
        feats["t:" + t] = 1.0
    for t in cue_tokens(s):
        feats[t] = 1.0
    n = len(s)
    if n <= 4:
        feats["shape:very_short"] = 1.0
    elif n <= 12:
        feats["shape:short"] = 1.0
    elif n <= 30:
        feats["shape:medium"] = 1.0
    else:
        feats["shape:long"] = 1.0
    if re.search(r"\d", s):
        feats["shape:digit"] = 1.0
    if re.search(r"20\d{2}", s):
        feats["shape:year"] = 1.0
    if re.search(r"[a-z]", s.lower()):
        feats["shape:latin"] = 1.0
    if s.endswith("?") or s.endswith("？"):
        feats["shape:qmark"] = 1.0
    if len(tokenize(s)) <= 1:
        feats["shape:one_token"] = 1.0
    return feats


def state_features(state: Any) -> dict[str, float]:
    return features_from_text(state_text(state))


def _get_path(state: Any, path: str) -> Any:
    cur = state
    for part in str(path or "").split("."):
        if part == "":
            continue
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except Exception:
                return None
        else:
            return None
    return cur


def eval_check(state: Any, spec: dict[str, Any]) -> bool:
    if not isinstance(spec, dict):
        return False
    path = spec.get("path")
    actual = _get_path(state, path) if path else spec.get("value")
    op = str(spec.get("op") or "truthy").lower()
    expected = spec.get("value")
    try:
        if op == "truthy":
            return bool(actual)
        if op == "falsy":
            return not bool(actual)
        if op == "exists":
            return actual is not None
        if op == "eq":
            return actual == expected
        if op == "ne":
            return actual != expected
        if op == "gte":
            return actual is not None and float(actual) >= float(expected)
        if op == "gt":
            return actual is not None and float(actual) > float(expected)
        if op == "lte":
            return actual is not None and float(actual) <= float(expected)
        if op == "lt":
            return actual is not None and float(actual) < float(expected)
        if op == "in":
            return actual in (expected or [])
        if op == "contains":
            return str(expected) in str(actual or "")
        if op == "not_contains":
            return str(expected) not in str(actual or "")
        if op == "len_gte":
            return actual is not None and len(actual) >= int(expected)
        if op == "len_lte":
            return actual is not None and len(actual) <= int(expected)
    except Exception:
        return False
    return False


def eval_checks(state: Any, checks: list[dict[str, Any]] | None) -> tuple[int, int, list[dict[str, Any]]]:
    passed = 0
    failed = 0
    trace: list[dict[str, Any]] = []
    for spec in checks or []:
        if not isinstance(spec, dict):
            continue
        ok = eval_check(state, spec)
        passed += 1 if ok else 0
        failed += 0 if ok else 1
        trace.append({"path": spec.get("path"), "op": spec.get("op"), "passed": ok})
    return passed, failed, trace


def semantic_overlap(source: str, target: str, idf: dict[str, float] | None = None) -> float:
    st = set(tokenize(source))
    tt = set(tokenize(target))
    if not st or not tt:
        return 0.0
    idf = idf or {}
    inter = st & tt
    num = sum(float(idf.get(t, 1.0)) for t in inter)
    den = sum(float(idf.get(t, 1.0)) for t in tt) ** 0.5 + 1e-6
    return min(1.0, num / den)
