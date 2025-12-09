from flask import Flask, render_template_string, request, redirect, url_for
from att_db import get_recent_attendance, get_all_users, set_user_name, init_db

app = Flask(__name__)

# Gọi đảm bảo DB đã tạo
init_db()

# =========================
# TEMPLATE: INDEX (Dashboard điểm danh realtime)
# =========================
TEMPLATE_INDEX = """
<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Điểm danh realtime</title>

  <!-- Bootstrap 5 -->
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
  <!-- Icons -->
  <link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.css" rel="stylesheet">

  <style>
    body { background: #0b1020; color: #e6e8ef; }
    .glass {
      background: rgba(255,255,255,.06);
      border: 1px solid rgba(255,255,255,.12);
      backdrop-filter: blur(8px);
      border-radius: 16px;
    }
    .muted { color: #aab0c0; }
    .badge-soft {
      border: 1px solid rgba(255,255,255,.15);
      background: rgba(255,255,255,.06);
    }
    .table thead th {
      color: #cbd3e6; background: rgba(255,255,255,.04);
      border-bottom: 1px solid rgba(255,255,255,.1);
      position: sticky; top: 0; z-index: 1;
    }
    .table td { border-color: rgba(255,255,255,.08); }
    .row-hover tbody tr:hover { background: rgba(255,255,255,.04); }
    .pulse-dot {
      width: 8px; height: 8px; border-radius: 50%;
      background: #22c55e; box-shadow: 0 0 0 0 rgba(34,197,94,1);
      animation: pulse 1.8s infinite;
      display: inline-block; margin-right: 6px;
    }
    @keyframes pulse {
      0% { box-shadow: 0 0 0 0 rgba(34,197,94,.9); }
      70% { box-shadow: 0 0 0 10px rgba(34,197,94,0); }
      100% { box-shadow: 0 0 0 0 rgba(34,197,94,0); }
    }
    .method-face { color:#60a5fa; }
    .method-finger { color:#f59e0b; }
  </style>
</head>

<body class="py-4">
<div class="container">

  <!-- Header -->
  <div class="d-flex flex-wrap justify-content-between align-items-center mb-3">
    <div>
      <h2 class="mb-1 fw-bold">
        <i class="bi bi-shield-check me-2"></i>Điểm danh realtime
      </h2>
      <div class="muted">
        <span class="pulse-dot"></span>Hệ thống đang hoạt động
        <span class="ms-3"><i class="bi bi-clock-history me-1"></i>Cập nhật mỗi 5s</span>
      </div>
    </div>
    <div class="mt-2 mt-sm-0">
      <a class="btn btn-outline-light btn-sm" href="{{ url_for('users') }}">
        <i class="bi bi-people me-1"></i>Quản lý sinh viên
      </a>
      <button class="btn btn-light btn-sm ms-1" onclick="window.location.reload()">
        <i class="bi bi-arrow-repeat me-1"></i>Làm mới
      </button>
    </div>
  </div>

  <!-- Quick stats -->
  <div class="row g-3 mb-3">
    <div class="col-12 col-md-4">
      <div class="glass p-3 h-100">
        <div class="muted mb-1">Tổng lượt điểm danh (hiển thị)</div>
        <div class="fs-3 fw-bold">{{ attendance|length }}</div>
      </div>
    </div>
    <div class="col-12 col-md-4">
      <div class="glass p-3 h-100">
        <div class="muted mb-1">Theo vân tay</div>
        <div class="fs-3 fw-bold">
          {{ attendance|selectattr(2, "equalto", "finger")|list|length }}
        </div>
      </div>
    </div>
    <div class="col-12 col-md-4">
      <div class="glass p-3 h-100">
        <div class="muted mb-1">Theo khuôn mặt</div>
        <div class="fs-3 fw-bold">
          {{ attendance|selectattr(2, "equalto", "face")|list|length }}
        </div>
      </div>
    </div>
  </div>

  <!-- Search + filter -->
  <div class="glass p-3 mb-3">
    <div class="row g-2 align-items-center">
      <div class="col-12 col-md-6">
        <div class="input-group">
          <span class="input-group-text bg-transparent text-light border-secondary">
            <i class="bi bi-search"></i>
          </span>
          <input id="searchInput" type="text" class="form-control bg-transparent text-light border-secondary"
                 placeholder="Tìm theo MSSV / tên / phương thức...">
        </div>
      </div>
      <div class="col-12 col-md-6 text-md-end">
        <div class="btn-group">
          <button class="btn btn-outline-light btn-sm active" data-filter="all">Tất cả</button>
          <button class="btn btn-outline-light btn-sm" data-filter="finger">Vân tay</button>
          <button class="btn btn-outline-light btn-sm" data-filter="face">Khuôn mặt</button>
        </div>
      </div>
    </div>
  </div>

  <!-- Table -->
  <div class="glass p-2">
    <div class="table-responsive" style="max-height:65vh">
      <table class="table table-dark table-hover row-hover align-middle mb-0">
        <thead>
          <tr>
            <th>ID log</th>
            <th>Thời gian</th>
            <th>User ID</th>
            <th>Tên</th>
            <th>Phương thức</th>
          </tr>
        </thead>
        <tbody id="attTable">
          {% for row in attendance %}
          <tr data-method="{{ row[2] }}">
            <td class="fw-semibold">{{ row[0] }}</td>
            <td class="muted">{{ row[1] }}</td>
            <td>{{ row[3] }}</td>
            <td>{{ row[4] or "" }}</td>
            <td>
              {% if row[2] == "face" %}
                <span class="badge badge-soft method-face">
                  <i class="bi bi-person-bounding-box me-1"></i>Khuôn mặt
                </span>
              {% elif row[2] == "finger" %}
                <span class="badge badge-soft method-finger">
                  <i class="bi bi-fingerprint me-1"></i>Vân tay
                </span>
              {% else %}
                <span class="badge badge-soft">{{ row[2] }}</span>
              {% endif %}
            </td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  </div>

  <div class="text-center muted small mt-3">
    © Hệ thống điểm danh sinh viên – Flask + Raspberry Pi
  </div>
</div>

<script>
  // Auto refresh mỗi 5s
  setInterval(() => window.location.reload(), 5000);

  // Search
  const searchInput = document.getElementById("searchInput");
  const rows = () => Array.from(document.querySelectorAll("#attTable tr"));
  searchInput.addEventListener("input", () => {
    const q = searchInput.value.toLowerCase();
    rows().forEach(r => {
      const text = r.innerText.toLowerCase();
      r.style.display = text.includes(q) ? "" : "none";
    });
  });

  // Filter buttons
  document.querySelectorAll("[data-filter]").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-filter]").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      const f = btn.getAttribute("data-filter");
      rows().forEach(r => {
        r.style.display = (f === "all" || r.dataset.method === f) ? "" : "none";
      });
    });
  });
</script>
</body>
</html>
"""

# =========================
# TEMPLATE: USERS (Quản lý sinh viên)
# =========================
TEMPLATE_USERS = """
<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Quản lý sinh viên</title>

  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
  <link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.css" rel="stylesheet">

  <style>
    body { background:#0b1020; color:#e6e8ef; }
    .glass {
      background: rgba(255,255,255,.06);
      border: 1px solid rgba(255,255,255,.12);
      backdrop-filter: blur(8px);
      border-radius: 16px;
    }
    .muted { color:#aab0c0; }
    .table thead th {
      color:#cbd3e6; background: rgba(255,255,255,.04);
      border-bottom: 1px solid rgba(255,255,255,.1);
      position: sticky; top:0;
    }
    .table td { border-color: rgba(255,255,255,.08); }
    input[type=text]{ background: transparent!important; color:#fff!important; }
  </style>
</head>

<body class="py-4">
<div class="container">
  <div class="d-flex justify-content-between align-items-center mb-3">
    <div>
      <h2 class="fw-bold mb-1"><i class="bi bi-people me-2"></i>Quản lý sinh viên</h2>
      <div class="muted">Cập nhật tên cho từng User ID</div>
    </div>
    <a class="btn btn-outline-light btn-sm" href="{{ url_for('index') }}">
      <i class="bi bi-arrow-left me-1"></i>Về trang điểm danh
    </a>
  </div>

  <div class="glass p-3 mb-3">
    <div class="input-group">
      <span class="input-group-text bg-transparent text-light border-secondary">
        <i class="bi bi-search"></i>
      </span>
      <input id="searchUser" type="text" class="form-control bg-transparent text-light border-secondary"
             placeholder="Tìm sinh viên theo User ID / tên / Finger ID...">
    </div>
  </div>

  <div class="glass p-2">
    <div class="table-responsive" style="max-height:70vh">
      <table class="table table-dark table-hover align-middle mb-0">
        <thead>
          <tr>
            <th>User ID</th>
            <th>Tên</th>
            <th>Finger ID</th>
            <th>Ngày tạo</th>
            <th class="text-end">Cập nhật</th>
          </tr>
        </thead>
        <tbody id="userTable">
          {% for u in users %}
          <tr>
            <form method="post" action="{{ url_for('update_user_name') }}">
              <td class="fw-semibold">
                {{ u[0] }}
                <input type="hidden" name="user_id" value="{{ u[0] }}">
              </td>
              <td>
                <input type="text" name="name" value="{{ u[1] or '' }}" class="form-control form-control-sm border-secondary">
              </td>
              <td class="muted">{{ u[2] }}</td>
              <td class="muted">{{ u[3] }}</td>
              <td class="text-end">
                <button type="submit" class="btn btn-light btn-sm">
                  <i class="bi bi-save me-1"></i>Lưu
                </button>
              </td>
            </form>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  </div>

  <div class="text-center muted small mt-3">
    Tổng số sinh viên: <b>{{ users|length }}</b>
  </div>
</div>

<script>
  const s = document.getElementById("searchUser");
  const rows = () => Array.from(document.querySelectorAll("#userTable tr"));
  s.addEventListener("input", () => {
    const q = s.value.toLowerCase();
    rows().forEach(r => {
      r.style.display = r.innerText.toLowerCase().includes(q) ? "" : "none";
    });
  });
</script>
</body>
</html>
"""

@app.route("/")
def index():
    attendance = get_recent_attendance(50)
    return render_template_string(TEMPLATE_INDEX, attendance=attendance)

@app.route("/users", methods=["GET"])
def users():
    users = get_all_users()
    return render_template_string(TEMPLATE_USERS, users=users)

@app.route("/users/update", methods=["POST"])
def update_user_name():
    user_id = request.form.get("user_id")
    name = request.form.get("name")
    if user_id:
        set_user_name(user_id, name)
    return redirect(url_for('users'))

if __name__ == "__main__":
    # host="0.0.0.0" để máy khác trong LAN truy cập được
    app.run(host="0.0.0.0", port=5000, debug=True)