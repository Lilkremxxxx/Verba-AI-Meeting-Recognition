# Verba

> Nền tảng hỗ trợ quản lý biên bản cuộc họp bằng AI: tải lên file ghi âm, chuyển giọng nói thành văn bản, tóm tắt nội dung chính và xuất tài liệu để chia sẻ.

## Mục lục

- [Dự án này làm gì?](#dự-án-này-làm-gì)
- [Tính năng chính](#tính-năng-chính)
- [Kiến trúc tổng quan](#kiến-trúc-tổng-quan)
- [Luồng xử lý chính](#luồng-xử-lý-chính)
- [Cấu trúc thư mục](#cấu-trúc-thư-mục)
- [Công nghệ sử dụng](#công-nghệ-sử-dụng)
- [Cách chạy local](#cách-chạy-local)
- [Biến môi trường cần thiết](#biến-môi-trường-cần-thiết)
- [API chính](#api-chính)
- [Trạng thái hiện tại](#trạng-thái-hiện-tại)
- [Định hướng phát triển](#định-hướng-phát-triển)

## Dự án này làm gì?

`Verba` là một ứng dụng full-stack hỗ trợ xử lý ghi âm cuộc họp. Người dùng có thể:

- đăng ký và đăng nhập tài khoản,
- tải lên file audio cuộc họp (`.mp3`, `.wav`),
- theo dõi trạng thái xử lý của từng cuộc họp,
- chạy phiên âm giọng nói sang văn bản,
- sinh tóm tắt AI theo cấu trúc rõ ràng,
- xem lại transcript theo mốc thời gian,
- xuất nội dung thành file `.docx`.

Mục tiêu của dự án là rút ngắn thời gian viết biên bản họp thủ công, đồng thời giúp người dùng nhanh chóng nắm được:

- nội dung tổng quan,
- các quyết định quan trọng,
- đầu việc cần thực hiện,
- các mốc thời gian đáng chú ý.

## Tính năng chính

### 1. Xác thực người dùng

- Đăng ký tài khoản bằng email và mật khẩu
- Đăng nhập bằng JWT
- Bảo vệ route phía frontend bằng `ProtectedRoute`
- Gắn token vào request API để tách dữ liệu theo từng người dùng

### 2. Quản lý cuộc họp

- Tạo mới cuộc họp bằng cách upload file ghi âm
- Lưu audio theo cấu trúc thư mục riêng cho từng user
- Hiển thị danh sách cuộc họp theo thời gian tạo
- Xem chi tiết từng cuộc họp
- Xóa cuộc họp và file lưu trữ liên quan

### 3. Phiên âm audio

- Nhận dạng ngay trên máy người dùng bằng [TinyASR](https://github.com/dkaraush/tinyasr) (WebAssembly), tiếng Việt hoặc tiếng Anh; máy chủ chỉ nhận văn bản
- Lần đầu trình duyệt tải model khoảng 40 MB rồi giữ lại cho các lần sau
- Khi trình duyệt không chạy được, có thể chuyển sang `faster-whisper` / `PhoWhisper` trên máy chủ
- Không phân biệt người nói
- Lưu transcript text và transcript segments vào PostgreSQL

### 4. Tóm tắt AI

- Tóm tắt từ transcript đã tạo
- Người dùng tự nhập API key và chọn model của Google Gemini, OpenAI, DeepSeek hoặc OpenRouter
- Key chỉ lưu trong trình duyệt, đi kèm từng yêu cầu tóm tắt; máy chủ không lưu và không ghi vào log
- Trả về summary có cấu trúc gồm:
  - `summary`
  - `decisions`
  - `tasks`
  - `deadlines`
- Có cơ chế chia transcript thành nhiều chunk nếu nội dung dài

### 5. Trải nghiệm đọc biên bản

- Audio player đồng bộ với transcript
- Highlight đoạn transcript theo thời gian phát
- Cho phép chỉnh sửa transcript trên giao diện
- Chỉnh sửa summary trực tiếp trên UI
- Xuất `.docx` chứa transcript và summary

## Kiến trúc tổng quan

```text
Frontend (React + Vite)
    |
    | HTTP + JWT
    v
Backend (FastAPI)
    |
    |-- PostgreSQL: users, meetings, transcript, summary
    |-- Local Storage: lưu file audio trong backend/uploads
    |-- STT dự phòng: PhoWhisper / faster-whisper
    |-- LLM: Gemini, OpenAI, DeepSeek hoặc OpenRouter, bằng API key của người dùng
```

## Luồng xử lý chính

### 1. Upload cuộc họp

1. Người dùng đăng nhập.
2. Chọn file audio và nhập tiêu đề cuộc họp.
3. Frontend gửi `multipart/form-data` đến `POST /meetings/upload`.
4. Backend lưu file vào `backend/uploads/{user_id}/{meeting_id}/...`.
5. Backend tạo bản ghi `meetings` với trạng thái ban đầu là `QUEUED`.

### 2. Chạy transcript

1. Tại trang chi tiết cuộc họp, người dùng chọn ngôn ngữ rồi bấm `Phân tích`.
2. Trình duyệt tải file ghi âm, cắt thành đoạn 60 giây và nhận dạng từng đoạn bằng TinyASR trong Web Worker.
3. Frontend gửi các đoạn văn bản kèm thời gian bằng `PUT /meetings/{meeting_id}/transcript`; trạng thái chuyển thành `DONE`.
4. Nếu trình duyệt không làm được, nút `Chạy trên máy chủ` gọi `POST /meetings/{meeting_id}/transcribe` để backend phiên âm.

### 3. Sinh summary

1. Người dùng nhập API key và chọn model một lần; `POST /llm/models` liệt kê các model mà key dùng được.
2. Frontend gọi `POST /meetings/{meeting_id}/summarize` kèm nhà cung cấp, key và model.
3. Backend trả summary đã lưu nếu có; nếu chưa có, hoặc khi `regenerate` là `true`, backend gửi transcript sang nhà cung cấp đó.
4. Kết quả được chuẩn hóa, lưu vào DB, rồi trả lại cho frontend. `GET /meetings/{meeting_id}/summary` chỉ đọc bản đã lưu.

## Cấu trúc thư mục

```text
verba/
|- backend/
|  |- app/
|  |  |- api/
|  |  |  |- endpoints/
|  |  |  |  |- auth.py
|  |  |  |  |- meetings.py
|  |  |  |  |- transcripts.py
|  |  |  |  `- summarize.py
|  |  |- core/
|  |  |- db/
|  |  |- schemas/
|  |  `- services/
|  |     |- stt/
|  |     `- storage/
|  |- uploads/
|  `- .env
|- frontend/
|  |- src/
|  |  |- components/
|  |  |- contexts/
|  |  |- pages/
|  |  |- services/
|  |  |- types/
|  |  `- utils/
|  `- public/
|- docker-compose.yml
`- PROCESS.md
```

## Công nghệ sử dụng

### Frontend

- React 18
- TypeScript
- Vite
- React Router
- TanStack Query
- Tailwind CSS
- shadcn/ui
- Framer Motion
- `docx` để export file Word

### Backend

- FastAPI
- asyncpg
- PostgreSQL
- JWT + passlib/argon2
- TinyASR (WebAssembly, trong trình duyệt)
- `faster-whisper`, PhoWhisper CTranslate2 (dự phòng trên máy chủ)
- httpx

## Cách chạy local

### Quick start (Docker)

You need [Docker](https://docs.docker.com/get-docker/) with Compose 2.24 or newer. From the repository root:

```bash
docker compose up --build
```

Then open <http://localhost:8080> and create an account. The API docs are at <http://localhost:8000/docs>. The database schema is created at startup.

**AI key for summaries.** The server has none. Each user opens a meeting, chooses Google Gemini, OpenAI, DeepSeek or OpenRouter, pastes their own API key and picks a model. The key stays in their browser. Copy `backend/.env.example` to `backend/.env` and set `SECRET_KEY` to stay logged in after a backend restart.

**Transcription.** It runs in the browser with TinyASR, whose models (72 MB) are downloaded and checked against a pinned SHA-256 while the frontend is built. Keep the page open until it is done. Serve Verba over https, or from localhost: on a plain http address the browser cannot keep the model and downloads it again each time.

**Transcription on the server.** Offered when the browser fails. The model is not in the image: the first run downloads the multilingual Whisper `medium` model (about 1.5 GB) into the `models` volume. Follow it with `docker compose logs -f backend`.

**PhoWhisper.** [PhoWhisper](https://github.com/VinAIResearch/PhoWhisper) is the model this project was built for, but it is not published by the faster-whisper authors and is not downloaded automatically. If you have PhoWhisper-medium converted to CTranslate2 format, copy it in and it is used instead of Whisper:

```bash
docker compose cp ./phowhisper-medium-ct2 backend:/app/.cache/phowhisper-medium-ct2
```

Stop with `docker compose down`. Adding `-v` also deletes the database, the uploads and the downloaded model.

### Run without Docker

You need Python 3.11, Node.js 22 and an empty PostgreSQL 13+ database.

Backend, from `backend/`:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then set SECRET_KEY and PG_*
uvicorn app.main:app --reload
```

Frontend, from `frontend/` (<http://localhost:8080>):

```bash
npm ci
npm run dev
```

If the backend is not at `http://localhost:8000`, copy `frontend/.env.example` to `frontend/.env` and change the address. Both `.env.example` files list every setting with its default.

### Tests

```bash
pip install -r backend/requirements-dev.txt
ruff check .
python -m pytest backend/tests

cd frontend
npx tsc --noEmit -p tsconfig.app.json
npm run build
npm test
```

`backend/tests/test_postgres.py` is skipped unless `VERBA_TEST_POSTGRES=1` and the `PG_*` variables point to an empty database. CI always runs it.

## Biến môi trường cần thiết

Backend đọc cấu hình chủ yếu từ `backend/.env`.

Ví dụ tối thiểu:

```env
SECRET_KEY=your_secret_key
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30

PG_HOST=localhost
PG_PORT=5432
PG_DBNAME=verba
PG_USER=postgres
PG_PASSWORD=your_password

MAX_UPLOAD_MB=500

PHOWHISPER_CT2_DIR=backend/.cache/phowhisper-medium-ct2
PHOWHISPER_DEVICE=cpu
PHOWHISPER_COMPUTE_TYPE=int8
PHOWHISPER_BATCH_SIZE=16
PHOWHISPER_BEAM_SIZE=1
```

Máy có GPU NVIDIA thì đặt `PHOWHISPER_DEVICE=cuda` và `PHOWHISPER_COMPUTE_TYPE=float16`. Danh sách đầy đủ nằm trong `backend/.env.example`.

## API chính

### Auth

- `POST /auth/register`
- `POST /auth/login`
- `GET /auth/me`

### Meetings

- `GET /meetings/`
- `GET /meetings/{meeting_id}`
- `POST /meetings/upload`
- `DELETE /meetings/{meeting_id}`
- `POST /meetings/{meeting_id}/transcribe`
- `GET /meetings/{meeting_id}/transcript`
- `POST /meetings/{meeting_id}/summarize`
- `GET /meetings/{meeting_id}/summary`

File ghi âm chỉ được trả qua đường dẫn có chữ ký và có hạn (`GET /media/{token}`), lấy từ `GET /meetings/{meeting_id}` của chính chủ cuộc họp.

Mô tả API đầy đủ xem tại `/docs` khi backend đang chạy.

## Trạng thái hiện tại

Dự án hiện đã có nền tảng tốt để demo luồng chính:

- auth,
- upload audio,
- lưu trữ cuộc họp,
- chạy transcript nền,
- lấy summary bằng AI,
- giao diện dashboard và detail page,
- export `.docx`.

Tuy nhiên, khi public lên GitHub nên lưu ý một số điểm:

- Endpoint `POST /summarize` hiện đang để `501 Not implemented`; frontend dùng `POST /meetings/{id}/summarize` thay thế.
- Bản cài mặc định dùng Whisper `medium` đa ngôn ngữ; muốn dùng PhoWhisper phải tự chép model đã chuyển sang CTranslate2 vào (xem phần Quick start).

## Định hướng phát triển

- Hoàn thiện endpoint cập nhật transcript sau chỉnh sửa
- Lưu chỉnh sửa summary xuống database thay vì chỉ giữ ở UI
- Bổ sung speaker diarization
- Thêm queue worker riêng cho tác vụ nặng thay vì dùng background task trực tiếp
- Viết migration và tài liệu setup database rõ ràng hơn
- Bổ sung test integration cho luồng upload -> transcript -> summary
- Hỗ trợ cloud storage thay cho local storage

## Vì sao dự án này hữu ích?

Với các team thường xuyên họp nội bộ, demo với khách hàng hoặc ghi âm phỏng vấn, `Verba` giúp:

- giảm thời gian ghi biên bản thủ công,
- dễ truy xuất quyết định và đầu việc,
- tăng khả năng chia sẻ lại nội dung họp,
- tạo nền tảng để phát triển các tính năng AI cho knowledge management sau này.

## Giấy phép

Dự án đang đi kèm file [LICENSE](./LICENSE).

---

Nếu bạn đang đọc repo này trên GitHub, cách hiểu ngắn gọn nhất là:

**Verba là một ứng dụng AI Meeting Assistant cho phép upload audio cuộc họp, chuyển thành transcript, tóm tắt nội dung quan trọng và xuất biên bản để sử dụng lại.**
