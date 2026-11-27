"""MindGrove主入口：Gradio界面。"""
from concurrent.futures import ThreadPoolExecutor
import gradio as gr
from parser import parse_file
from notes import generate_notes
from mindmap import build_mindmap_html, generate_outline
from questions import generate_quiz
from splash import splash_bg_data, BRAND, TAGLINE
from exporter import export_bundle

# 灰酒红学院派主题（深炭灰#2f2f33+酒红#7c2e3a+暖灰+纸白）
ACADEMIC_THEME = gr.themes.Soft(
    primary_hue=gr.themes.Color(
        c50="#f7ecee", c100="#eed7db", c200="#ddb3ba", c300="#c88a94",
        c400="#a85864", c500="#7c2e3a", c600="#6b2630", c700="#5a1f28",
        c800="#4a1920", c900="#3a1319", c950="#270d11",
    ),
    neutral_hue=gr.themes.Color(
        c50="#f6f5f4", c100="#edeceb", c200="#dad9d8", c300="#bcbbba",
        c400="#979695", c500="#787776", c600="#605f5e", c700="#4d4c4b",
        c800="#3a3938", c900="#2f2f33", c950="#222221",
    ),
).set(
    body_background_fill="#f5f4f3",
    block_background_fill="#ffffff",
    button_primary_background_fill="#7c2e3a",
    button_primary_background_fill_hover="#63222d",
    button_primary_text_color="#ffffff",
    border_color_primary="#d8d8db",
)

CUSTOM_CSS = """
h1 { color: #2f2f33; }
.selected, [aria-selected="true"] { color: #7c2e3a; font-weight: 600; }

/* 隐藏Gradio默认footer（API入口、Gradio标识、英文设置面板入口） */
footer { display: none !important; }

/* 隐藏Gradio自带浮动进度条（absolute浮层会与状态文字重叠），进度统一由状态文字承载 */
.wrap.translucent, .progress-level { display: none !important; }

/* ===== 启动页全屏遮罩（Gradio组件，visible控制，进入后永久隐藏） ===== */
#mg-splash {
  position: fixed; inset: 0; z-index: 9999;
  margin: 0; padding: 0;
  border: none !important; box-shadow: none !important;
  border-radius: 0 !important;
  background-image: url('data:image/jpeg;base64,__SPLASH_BG__');
  background-size: contain; background-position: center;
  background-repeat: no-repeat; background-color: #f5f2ee;
  overflow: hidden;
}
#mg-splash .gr-group, #mg-splash .styler {
  background: transparent; border: none !important;
  box-shadow: none !important; border-radius: 0; margin: 0;
}
#mg-splash .styler {
  position: absolute; inset: 0; display: block;
}
#mg-splash .block, #mg-splash .block .wrap, #mg-splash .prose {
  padding: 0; margin: 0; background: transparent !important;
  border: none !important; box-shadow: none !important;
}
#mg-splash-brand {
  position: absolute; left: 6%; top: 60%; z-index: 2; pointer-events: none;
}
#mg-splash-brand p {
  color: #2f2f33 !important; font-size: 52px; font-weight: 700;
  letter-spacing: 4px; margin: 0; line-height: 1.1;
  text-shadow: 0 0 24px rgba(255,255,255,.8), 0 3px 18px rgba(124,46,58,.18);
}
#mg-splash-tagline {
  position: absolute; left: 6%; top: calc(60% + 58px);
  z-index: 2; pointer-events: none;
}
#mg-splash-tagline p {
  color: #7c2e3a !important; font-size: 18px; letter-spacing: 6px;
  margin: 0; text-shadow: 0 1px 10px rgba(255,255,255,.7);
}
/* 透明热区：铺满整个启动页，任意位置可点击进入，无可见按钮样式 */
#mg-splash-hit {
  position: absolute; inset: 0; z-index: 1;
  width: 100%; height: 100%; min-height: 100%;
  margin: 0; padding: 0; cursor: pointer;
  background: transparent !important; color: transparent !important;
  border: none !important; box-shadow: none !important; border-radius: 0 !important;
}
""".replace("__SPLASH_BG__", splash_bg_data())

NUM_QUIZ = 5
N_CHOICE = 3
N_FILL = 2

# 公式分隔符：块级$$...$$换行显示，行内$...$内嵌显示（默认仅支持$$，需显式补上$）
LATEX_DELIMITERS = [
    {"left": "$$", "right": "$$", "display": True},
    {"left": "$", "right": "$", "display": False},
]


def _make_notes(raw):
    return generate_notes(raw)


def _make_mindmap(raw):
    outline_md = generate_outline(raw)
    return build_mindmap_html(outline_md)


def _make_quiz(raw):
    return generate_quiz(raw, n_choice=N_CHOICE, n_fill=N_FILL)


def _hidden_quiz():
    """返回一组全部隐藏的自测题组件更新。"""
    hidden = gr.update(visible=False)
    return ([hidden] * NUM_QUIZ,           # 题干
            [hidden] * NUM_QUIZ,           # 选择Radio
            [hidden] * NUM_QUIZ,           # 填空Textbox
            [hidden] * NUM_QUIZ)           # 反馈


def _error_return(message, stems, radios, textboxes, fbs, hidden):
    """错误时的完整29位置返回（status显示错误，其余安全兜底）。"""
    return ("", message, "", [],
            *stems, *radios, *textboxes, *fbs,
            hidden, hidden, hidden,
            gr.update(value=message, visible=True),
            hidden)


def process(file, progress=gr.Progress()):
    """生成器：实时更新全局状态提示，最终输出笔记、导图、题目三件套。"""
    stems, radios, textboxes, fbs = _hidden_quiz()
    hidden = gr.update(visible=False)
    if file is None:
        yield _error_return("请先上传课件文件。", stems, radios,
                            textboxes, fbs, hidden)
        return

    # 1. 解析文档
    progress(0.08, desc="正在解析课件...")
    yield _mid("正在上传并解析课件，请稍候...")
    try:
        raw = parse_file(file.name)
    except Exception as err:
        yield _error_return(f"课件解析失败：{err}", stems, radios,
                            textboxes, fbs, hidden)
        return
    if not raw.strip():
        yield _error_return("未能从课件中提取到文字，请确认文件内容。",
                            stems, radios, textboxes, fbs, hidden)
        return

    # 2. 笔记/导图/题目并行生成
    progress(0.15, desc="正在并行生成笔记、思维导图、自测题...")
    yield _mid("解析完成，正在并行生成笔记、思维导图、自测题...")
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_note = pool.submit(_make_notes, raw)
        f_mm = pool.submit(_make_mindmap, raw)
        f_q = pool.submit(_make_quiz, raw)
        try:
            note_md = f_note.result()
        except Exception as err:
            note_md = f"笔记生成失败：{err}"
        try:
            mindmap_html = f_mm.result()
        except Exception as err:
            mindmap_html = f"<div style='padding:16px;color:#6e6e73'>思维导图生成失败：{err}</div>"
        try:
            qs = f_q.result()
        except Exception:
            qs = []

    progress(1.0, desc="整理完成")

    # 组装自测题组件
    stem_up, radio_up, text_up, fb_up = [], [], [], []
    for i in range(NUM_QUIZ):
        if i < len(qs):
            q = qs[i]
            stem_up.append(gr.update(value=f"**第{i+1}题**　{q['question']}", visible=True))
            fb_up.append(gr.update(value="", visible=True))
            if q["type"] == "choice":
                choices = [f"{chr(65+j)}. {opt}" for j, opt in enumerate(q["options"])]
                radio_up.append(gr.update(choices=choices, value=None,
                                          interactive=True, visible=True))
                text_up.append(gr.update(value="", visible=False))
            else:
                radio_up.append(gr.update(visible=False))
                text_up.append(gr.update(value="", label="请输入答案",
                                         interactive=True, visible=True))
        else:
            stem_up.append(hidden)
            radio_up.append(hidden)
            text_up.append(hidden)
            fb_up.append(hidden)

    quiz_ready = len(qs) > 0
    btn_update = gr.update(visible=quiz_ready)
    score_update = gr.update(value="", visible=False)
    status_update = gr.update(value="**整理完成**，可切换上方标签查看，并在下方导出下载。",
                              visible=True)
    yield (note_md, note_md, mindmap_html, qs,
           *stem_up, *radio_up, *text_up, *fb_up,
           btn_update, btn_update, btn_update,
           status_update, score_update)


# 输出组件总数29，status_out的索引位置27（0-based）
_N_OUTPUT = 29
_STATUS_IDX = 27


def _mid(text):
    """中间进度：仅更新status_out，其余组件保持不变。"""
    updates = [gr.update()] * _N_OUTPUT
    updates[_STATUS_IDX] = gr.update(value=text, visible=True)
    return tuple(updates)


def _fill_is_correct(user: str, acceptable: list) -> bool:
    """填空题判分：精确匹配优先，辅以双向包含匹配（容忍表述差异）。"""
    if not user:
        return False
    u = user.strip().lower().replace(" ", "")
    if not u:
        return False
    for ans in acceptable:
        a = ans.strip().lower().replace(" ", "")
        if not a:
            continue
        if u == a:
            return True
        # 较短的正确答案用包含匹配，避免单字误判
        if len(a) >= 2 and (a in u):
            return True
        if len(u) >= 3 and (u in a):
            return True
    return False


def grade_quiz(qs, *values):
    """values前半为Radio选择，后半为Textbox填空。逐题判分，锁定输入。"""
    choices_in = values[:NUM_QUIZ]
    fills_in = values[NUM_QUIZ:]

    fb_up, radio_up, text_up = [], [], []
    correct_count = 0
    for i in range(NUM_QUIZ):
        if i >= len(qs):
            fb_up.append(gr.update(visible=False))
            radio_up.append(gr.update(visible=False))
            text_up.append(gr.update(visible=False))
            continue
        q = qs[i]
        if q["type"] == "choice":
            choices = [f"{chr(65+j)}. {opt}" for j, opt in enumerate(q["options"])]
            correct_choice = choices[ord(q["answer"]) - 65]
            chosen = choices_in[i]
            if chosen == correct_choice:
                correct_count += 1
                head = "✅ **回答正确**"
            elif chosen is None:
                head = "⚠️ **未作答**"
            else:
                head = "❌ **回答错误**"
            fb_up.append(gr.update(
                value=f"{head}　正确答案：{q['answer']}\n\n解析：{q['explanation']}",
                visible=True))
            radio_up.append(gr.update(choices=choices, value=chosen,
                                      interactive=False, visible=True))
            text_up.append(gr.update(visible=False))
        else:
            user = fills_in[i]
            if _fill_is_correct(user, q.get("acceptable", [q["answer"]])):
                correct_count += 1
                head = "✅ **回答正确**"
            elif not user or not user.strip():
                head = "⚠️ **未作答**"
            else:
                head = "❌ **回答错误**"
            fb_up.append(gr.update(
                value=f"{head}　参考答案：{q['answer']}\n\n解析：{q['explanation']}",
                visible=True))
            radio_up.append(gr.update(visible=False))
            text_up.append(gr.update(value=user, interactive=False, visible=True))

    total = min(len(qs), NUM_QUIZ)
    score = (f"### 本次得分：{correct_count}/{total}"
             f"（{round(correct_count/total*100) if total else 0}分）")
    return (*fb_up, *radio_up, *text_up, gr.update(value=score, visible=True))


def reset_quiz(qs):
    """清空作答，重新作答。"""
    fb_up, radio_up, text_up = [], [], []
    for i in range(NUM_QUIZ):
        if i < len(qs):
            q = qs[i]
            fb_up.append(gr.update(value="", visible=True))
            if q["type"] == "choice":
                choices = [f"{chr(65+j)}. {opt}" for j, opt in enumerate(q["options"])]
                radio_up.append(gr.update(choices=choices, value=None,
                                          interactive=True, visible=True))
                text_up.append(gr.update(visible=False))
            else:
                radio_up.append(gr.update(visible=False))
                text_up.append(gr.update(value="", interactive=True, visible=True))
        else:
            fb_up.append(gr.update(visible=False))
            radio_up.append(gr.update(visible=False))
            text_up.append(gr.update(visible=False))
    return (*fb_up, *radio_up, *text_up, gr.update(value="", visible=False))


def enter_edit(note_text):
    """进入编辑模式：显示编辑框并加载当前笔记。"""
    return (gr.update(visible=False),
            gr.update(value=note_text, visible=True),
            gr.update(visible=False),
            gr.update(visible=True))


def save_edit(edited):
    """保存修改：把编辑内容写回权威state与Markdown，退出编辑模式。"""
    return (edited,
            gr.update(value=edited, visible=True),
            gr.update(visible=False),
            gr.update(visible=True),
            gr.update(visible=False))


def export_one(kind, notes, mm_html, quiz):
    """生成导出文件并返回对应文件路径，供DownloadButton下载。"""
    note_p, mm_p, quiz_p, zip_p = export_bundle(notes, mm_html, quiz)
    return {"note": note_p, "mindmap": mm_p,
            "quiz": quiz_p, "zip": zip_p}[kind]


with gr.Blocks(title="MindGrove - AI学习资料整理助手") as demo:
    # 启动页：Gradio组件，点进入应用后永久隐藏，切换主题不重显
    with gr.Group(elem_id="mg-splash", visible=True) as splash_group:
        gr.Markdown(BRAND, elem_id="mg-splash-brand")
        gr.Markdown(TAGLINE, elem_id="mg-splash-tagline")
        # 无文字透明热区：铺满整个启动页，点击任意位置进入，不显示可见按钮
        enter_btn = gr.Button("", elem_id="mg-splash-hit")

    gr.Markdown("# MindGrove\n上传课程课件，自动生成结构化笔记、思维导图与自测题。")
    file_in = gr.File(label="上传课件（PDF/PPT/Word）",
                      file_types=[".pdf", ".pptx", ".docx", ".ppt", ".doc"])
    btn = gr.Button("开始整理", variant="primary")
    # 全局状态提示：始终在当前页面可见，无需切到思维导图tab
    status_out = gr.Markdown("")

    with gr.Tab("结构化笔记"):
        note_state = gr.State("")
        note_out = gr.Markdown(latex_delimiters=LATEX_DELIMITERS)
        note_edit = gr.Textbox(label="编辑笔记（支持Markdown语法）",
                               lines=22, visible=False)
        with gr.Row():
            edit_btn = gr.Button("编辑笔记", visible=False)
            save_btn = gr.Button("保存修改", variant="primary", visible=False)
    with gr.Tab("思维导图"):
        mindmap_out = gr.HTML()
    with gr.Tab("自测题"):
        quiz_state = gr.State([])
        stems, radios, textboxes, feedbacks = [], [], [], []
        for i in range(NUM_QUIZ):
            with gr.Group():
                stems.append(gr.Markdown(visible=False))
                radios.append(gr.Radio(choices=[], label=f"第{i+1}题", visible=False))
                textboxes.append(gr.Textbox(visible=False))
                feedbacks.append(gr.Markdown(visible=False))
        with gr.Row():
            submit_btn = gr.Button("提交答案", variant="primary", visible=False)
            reset_btn = gr.Button("重新作答", visible=False)
        score_out = gr.Markdown(visible=False)

    with gr.Group():
        gr.Markdown("### 成果导出\n整理完成后，可分别下载或一键打包下载。")
        with gr.Row():
            dl_note = gr.DownloadButton("下载笔记（Markdown）", variant="secondary")
            dl_mm = gr.DownloadButton("下载思维导图（HTML）", variant="secondary")
            dl_quiz = gr.DownloadButton("下载自测题（Markdown）", variant="secondary")
            dl_zip = gr.DownloadButton("一键打包下载（ZIP）", variant="primary")

    # 进入应用：隐藏启动页
    enter_btn.click(lambda: gr.update(visible=False), outputs=splash_group)

    # 开始整理（生成器，实时更新status_out）
    process_outputs = [note_state, note_out, mindmap_out, quiz_state,
                       *stems, *radios, *textboxes, *feedbacks,
                       submit_btn, reset_btn, edit_btn, status_out, score_out]
    btn.click(process, inputs=file_in, outputs=process_outputs)

    # 人工校验：进入编辑 / 保存修改
    edit_btn.click(enter_edit, inputs=note_state,
                   outputs=[note_out, note_edit, edit_btn, save_btn])
    save_btn.click(save_edit, inputs=note_edit,
                   outputs=[note_state, note_out, note_edit,
                            edit_btn, save_btn])

    # 提交答案
    grade_outputs = [*feedbacks, *radios, *textboxes, score_out]
    submit_btn.click(grade_quiz, inputs=[quiz_state, *radios, *textboxes],
                     outputs=grade_outputs)
    # 重新作答
    reset_btn.click(reset_quiz, inputs=quiz_state, outputs=grade_outputs)

    # 成果导出：点击生成对应文件并下载（笔记用编辑后的权威state）
    export_inputs = [note_state, mindmap_out, quiz_state]
    dl_note.click(lambda n, m, q: export_one("note", n, m, q),
                  inputs=export_inputs, outputs=dl_note)
    dl_mm.click(lambda n, m, q: export_one("mindmap", n, m, q),
                inputs=export_inputs, outputs=dl_mm)
    dl_quiz.click(lambda n, m, q: export_one("quiz", n, m, q),
                  inputs=export_inputs, outputs=dl_quiz)
    dl_zip.click(lambda n, m, q: export_one("zip", n, m, q),
                 inputs=export_inputs, outputs=dl_zip)


if __name__ == "__main__":
    demo.queue(max_size=10, default_concurrency_limit=2)
    demo.launch(theme=ACADEMIC_THEME, css=CUSTOM_CSS)
