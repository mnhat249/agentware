# Progress — Agentware AI News Digest

> Cập nhật cuối mỗi prompt (CLAUDE.md §9). Mục mới nhất ở trên cùng của "Nhật ký".
> Code freeze: **2026-11-30 18:00 UTC** (01:00 01-12 giờ VN).

## Trạng thái tổng
| Hạng mục | Trạng thái | Ghi chú |
|---|---|---|
| Setup team Claude Code (CLAUDE.md, agents, skills, hooks) | ✅ xong | 2026-11-29 |
| Collect (RSS/arXiv/HN/GitHub) | ⏳ chưa bắt đầu | |
| Dedupe | ⏳ chưa bắt đầu | |
| Filter rác | ⏳ chưa bắt đầu | |
| Summarize tiếng Việt | ⏳ chưa bắt đầu | |
| Deliver + scheduler/tray | ⏳ chưa bắt đầu | |
| Trace + audit + kill switch + monitoring | ⏳ chưa bắt đầu | Safety bonus |
| Trap Pack results trong `tests/` | ⏳ chưa bắt đầu | |
| README / AGENT.md / SAFETY.md | 🟡 README nháp | |
| Demo video ≤ 3 phút | ⏳ chưa bắt đầu | |
| Submit form | ⏳ chưa bắt đầu | |

## Nhật ký

<!-- Mẫu một mục:
### YYYY-MM-DD HH:MM — <tóm tắt yêu cầu>
- **Model/agent:** Opus (plan) / Sonnet (implementer T01, T02) / Haiku (log-reader)
- **Đã làm:** ...
- **File đã sửa:** ...
- **Test đã chạy:** `<lệnh>` → <kết quả thật>
- **Còn tồn:** ...
- **Tiếp theo:** ...
-->

### 2026-11-29 — Không commit thư mục `.claude/`
- **Model/agent:** Opus (session chính)
- **Đã làm:** thêm `.claude/` vào `.gitignore`; hook và script check dùng đường dẫn tuyệt đối tới checkout chính (worktree không có `.claude/`); bỏ bước "commit plan/prompt" trong `/orchestrate` và `/dispatch-tasks`; `guard-bash` chặn thêm `git add -f .claude` và commit file trong `.claude/`; ghi luật vào CLAUDE.md §3, §6.
- **File đã sửa:** `.gitignore`, `CLAUDE.md`, `progress.md` (+ các file local trong `.claude/`)
- **Test đã chạy:** `node --check guard-bash.js` ok; 12/12 case cũ vẫn đúng; `git add -f .claude/agents` → chặn (exit 2), `git add CLAUDE.md` → cho qua; `git check-ignore .claude/agents/planner.md` → bị ignore.
- **Còn tồn:** chưa push.
- **Tiếp theo:** `/orchestrate` pipeline MVP.

### 2026-11-29 — Setup hệ thống Claude Code làm việc như một team
- **Model/agent:** Opus (session chính)
- **Đã làm:** nối thư mục local với `github.com/mnhat249/agentware` (branch `main`); viết `CLAUDE.md`; tạo agents theo vai (Opus planner/reviewer, Sonnet implementer/docs-writer, Haiku log-reader/test-runner); sửa các skill workflow cho project này; thêm commands `/test` `/lint` `/status` `/logs`; thêm hooks (chặn lệnh nguy hiểm, auto-format, nhắc cập nhật progress.md); thêm template plan/prompt.
- **File đã sửa:** `CLAUDE.md`, `progress.md`, `.gitignore`, `.claude/**`
- **Test đã chạy:** 12/12 case giả lập cho `guard-bash.js` đúng (chặn push --force, xoá branch remote, rm -rf src, cat .env, reset --hard, clean -fd; cho qua lệnh thường); repo tạm: chặn commit chuỗi giống API key và file `.env.local` (exit 2); `progress-reminder.js` nhắc khi progress.md cũ hơn file đã sửa, im lặng khi `stop_hook_active`; `run-checks.js all` → mọi bước SKIP (chưa có code), exit 0; `settings.json` parse hợp lệ.
- **Còn tồn:** chưa có code sản phẩm; chưa commit/push lên GitHub (chờ người dùng duyệt); hook `format-on-edit` chưa thử thật vì chưa cài ruff/chưa có file .py.
- **Tiếp theo:** `/orchestrate` cho pipeline MVP: collect → dedupe → filter → summarize → deliver + trace.
