"""第 8 步（下）第三段：把你写的 Harness 交给 smolagents 去转。

这个文件是和 smolagents 对接的管道，我写好了。它只做四件事：
  1. 用 make_tools 把套了门禁的工具交给 ToolCallingAgent
  2. 每走完一步：步数加 1、存档；发现运行已暂停（在等审批）就让 agent 停下
  3. agent 停下后，判断最后的状态：等审批 / 完成 / 步数用完
  4. 恢复：先调你写的 resume_write，写完文件再让 agent 接着跑
"""
from smolagents import ToolCallingAgent
from smolagents.monitoring import LogLevel
from smolagents.utils import AgentError, AgentMaxStepsError

from my_harness.audit import append, read_all
from my_harness.checkpoint import save
from my_harness.harness import make_tools, resume_write


def _report(run, answer=None):
    s = run["state"]
    return {"status": s["status"], "steps": s.get("steps", 0), "tool_calls": s["tool_calls"],
            "applied": list(s["applied"]), "pending": (s.get("pending") or {}).get("ticket"), "answer": answer}


def _go(run, model, prompt, max_steps, final_check):
    state = run["state"]
    hit_max = []

    def on_step(step, agent=None):
        if isinstance(step.error, AgentMaxStepsError):      # 步数用完后 smolagents 的兜底步，不算数
            hit_max.append(1)
            return
        state["steps"] = state.get("steps", 0) + 1
        save(run["ckpt"], state)
        if state["status"] != "RUNNING" and agent is not None:
            agent.interrupt()                               # 在等审批：让 agent 在下一步开始前停下

    checks = []
    if final_check is not None:
        # smolagents 的规矩：返回 False 表示「不接受这次完成」，它会把原因告诉模型，让模型接着干
        checks = [lambda answer, memory=None, agent=None: final_check(run, answer)]

    agent = ToolCallingAgent(tools=make_tools(run), model=model, max_steps=max_steps,
                             step_callbacks=[on_step], final_answer_checks=checks,
                             max_tool_threads=1, verbosity_level=LogLevel.OFF)
    answer = None
    try:
        answer = agent.run(prompt)
    except AgentError:
        pass                                                # 被 interrupt 打断会走到这里

    if state["status"] == "RUNNING":
        if hit_max:
            state["status"], answer = "INCOMPLETE", None    # 步数用完：没做完，兜底回答不算
        elif answer is not None:
            state["status"] = "COMPLETED"
    append(run["audit"], "run.stopped", {"status": state["status"], "steps": state.get("steps", 0)})
    save(run["ckpt"], state)
    return _report(run, answer)


def start_run(run, model, task, max_steps=8, final_check=None):
    """开始一次新的运行。"""
    run["state"]["task"] = task
    append(run["audit"], "run.started", {"task": task})
    return _go(run, model, task, max_steps, final_check)


def resume_run(run, model, max_steps=8, final_check=None):
    """从存档恢复：先处理那张在等的单子，能继续就让模型接着干。"""
    state = run["state"]
    outcome = resume_write(run)                             # ← 你写的
    append(run["audit"], "run.resumed", {"outcome": outcome})
    if state["status"] != "RUNNING":                        # 还在等，或者交给人了
        return _report(run)
    done = [f"{e['event']} {e.get('path', '')}" for e in read_all(run["audit"])
            if e["event"] in ("write.applied", "write.rejected", "write.refused")]
    prompt = (f"继续之前的任务：{state['task']}\n"
              f"上一次停下是因为在等人工审批，结果是：{outcome}。\n"
              f"到目前为止写入的情况：{done}\n请接着完成任务。")
    return _go(run, model, prompt, max_steps, final_check)
