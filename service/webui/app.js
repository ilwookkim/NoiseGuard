(() => {
  let jwtToken = localStorage.getItem("noiseguard_jwt") || "";

  const headers = () => ({
    "Content-Type": "application/json",
    "Authorization": jwtToken ? `Bearer ${jwtToken}` : "",
  });

  const statusEl = document.getElementById("status");
  const stateEl = document.getElementById("state");
  const reasonEl = document.getElementById("reason");
  const countEl = document.getElementById("count");
  const dbEl = document.getElementById("db");
  const thresholdEl = document.getElementById("threshold");
  const remainingEl = document.getElementById("remaining");

  const thresholdInput = document.getElementById("threshold_db");
  const offsetInput = document.getElementById("user_offset_db");
  const blockInput = document.getElementById("block_seconds");
  const debounceInput = document.getElementById("debounce_seconds");
  const cooldownInput = document.getElementById("cooldown_seconds");
  let settingsDirty = false;
  const inputs = [thresholdInput, offsetInput, blockInput, debounceInput, cooldownInput];

  const isEditing = () => {
    return settingsDirty || inputs.includes(document.activeElement);
  };

  const updateStatus = async () => {
    try {
      const res = await fetch("/api/status", { headers: headers() });
      if (!res.ok) {
        statusEl.textContent = "Unauthorized or service unavailable";
        document.getElementById("loginCard").style.display = "block";
        document.getElementById("mainContent").style.display = "none";
        return;
      }
      const data = await res.json();
      statusEl.textContent = "Online";
      stateEl.textContent = data.state || "-";
      reasonEl.textContent = data.block_reason || "-";
      countEl.textContent = data.count ?? "-";
      dbEl.textContent = data.current_db != null ? data.current_db.toFixed(1) : "-";
      thresholdEl.textContent = data.threshold_db ?? "-";
      remainingEl.textContent = data.remaining_block_seconds ?? "-";

      const setValue = (input, value) => {
        input.value = value ?? "";
      };
      if (!isEditing()) {
        setValue(thresholdInput, data.threshold_db);
        setValue(offsetInput, data.user_offset_db);
        setValue(blockInput, data.block_seconds);
        setValue(debounceInput, data.debounce_seconds);
        setValue(cooldownInput, data.cooldown_seconds);
      }
    } catch (err) {
      statusEl.textContent = "Offline";
    }
  };

  const login = async () => {
    const username = document.getElementById("login_user").value;
    const password = document.getElementById("login_pass").value;
    const status = document.getElementById("loginStatus");
    try {
      const res = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      if (!res.ok) {
        status.textContent = "Login failed";
        return;
      }
      const data = await res.json();
      jwtToken = data.token;
      localStorage.setItem("noiseguard_jwt", jwtToken);
      status.textContent = "Login OK";
      document.getElementById("loginCard").style.display = "none";
      document.getElementById("mainContent").style.display = "block";
      updateStatus();
    } catch (err) {
      status.textContent = "Login error";
    }
  };

  const logout = async () => {
    await fetch("/api/logout", { method: "POST", headers: headers() });
    jwtToken = "";
    localStorage.removeItem("noiseguard_jwt");
    document.getElementById("loginCard").style.display = "block";
    document.getElementById("mainContent").style.display = "none";
    statusEl.textContent = "Logged out";
  };

  const changePassword = async () => {
    const oldPassword = document.getElementById("old_password").value;
    const newPassword = document.getElementById("new_password").value;
    await fetch("/api/change_password", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
    });
  };

  document.getElementById("loginBtn").addEventListener("click", login);
  document.getElementById("logoutBtn").addEventListener("click", logout);
  document.getElementById("changePassword").addEventListener("click", changePassword);

  document.getElementById("blockNow").addEventListener("click", async () => {
    await fetch("/api/block_now", { method: "POST", headers: headers() });
    setTimeout(updateStatus, 500);
  });

  document.getElementById("unblockNow").addEventListener("click", async () => {
    await fetch("/api/unblock_now", { method: "POST", headers: headers() });
    setTimeout(updateStatus, 500);
  });

  document.getElementById("saveConfig").addEventListener("click", async () => {
    const payload = {
      threshold_db: parseFloat(thresholdInput.value),
      user_offset_db: parseFloat(offsetInput.value),
      block_seconds: parseInt(blockInput.value, 10),
      debounce_seconds: parseFloat(debounceInput.value),
      cooldown_seconds: parseFloat(cooldownInput.value),
    };
    if (!Number.isNaN(payload.block_seconds) && payload.block_seconds < 4) {
      statusEl.textContent = "Block seconds must be >= 4";
      return;
    }
    Object.keys(payload).forEach((key) => {
      if (Number.isNaN(payload[key])) {
        delete payload[key];
      }
    });
    const res = await fetch("/api/config", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const text = await res.text();
      statusEl.textContent = `Save failed (${res.status}) ${text}`;
    } else {
      statusEl.textContent = "Saved";
      settingsDirty = false;
    }
    setTimeout(updateStatus, 500);
  });

  const markDirty = () => {
    settingsDirty = true;
  };

  inputs.forEach((input) => {
    input.addEventListener("input", markDirty);
    input.addEventListener("focus", markDirty);
  });

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/ui/sw.js");
  }

  if (!jwtToken) {
    document.getElementById("loginCard").style.display = "block";
    document.getElementById("mainContent").style.display = "none";
  } else {
    document.getElementById("loginCard").style.display = "none";
    document.getElementById("mainContent").style.display = "block";
  }

  updateStatus();
  setInterval(updateStatus, 2000);
})();
