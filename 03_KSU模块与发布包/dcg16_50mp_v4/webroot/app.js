"use strict";

const script = "/system/bin/sh /data/adb/modules/dcg16_50mp/dcg.sh ";
const commands = Object.freeze({
  status: script + "status",
  on: script + "on",
  off: script + "off",
  restart: script + "restart",
});
const errors = Object.freeze({
  "busy": "相机操作正在进行。",
  "unsupported-device": "当前固件或内核超出此版本的兼容范围。",
  "module-disabled": "请先在 KernelSU 中启用模块。",
  "camera-status-unavailable": "暂时无法读取相机会话。",
  "camera-in-use": "请先关闭正在使用相机的其他应用。",
  "motioncam-missing": "请先安装 MotionCam Pro。",
  "motioncam-stop-failed": "MotionCam Pro 关闭失败。",
  "dcg-switch-failed-rolled-back": "DCG 切换失败，已恢复原来的状态。",
  "camera-stop-failed": "停止相机服务失败。",
  "camera-start-failed-rolled-back": "相机服务启动失败，已恢复原来的 DCG 状态。",
  "camera-recovery-failed": "相机服务恢复失败，请重新打开页面查看 DCG 状态。",
  "motioncam-start-failed": "相机服务已启动，MotionCam Pro 打开失败。",
});

const panel = document.querySelector(".controls");
const stateText = document.querySelector("#state");
const detail = document.querySelector("#detail");
const buttons = [...document.querySelectorAll("[data-command]")];
let state;
let ready = false;
let busy = false;
let callbackId = 0;

function run(command) {
  return new Promise((resolve, reject) => {
    const callback = "x90Dcg_" + Date.now() + "_" + callbackId++;
    const timer = window.setTimeout(() => {
      delete window[callback];
      reject(new Error("KernelSU 操作超时，请重新打开页面查看状态。"));
    }, 125000);
    window[callback] = (code, stdout, stderr) => {
      window.clearTimeout(timer);
      delete window[callback];
      const output = String(stdout) + "\n" + String(stderr);
      if (Number(code) === 0) {
        resolve(output);
      } else {
        const reason = /^ERROR=(\S+)/m.exec(output)?.[1];
        reject(new Error(errors[reason] || "模块命令执行失败。"));
      }
    };
    try {
      window.ksu.exec(commands[command], "{}", callback);
    } catch {
      window.clearTimeout(timer);
      delete window[callback];
      reject(new Error("请从 KernelSU 模块列表打开此页面。"));
    }
  });
}

function message(text, error = false) {
  detail.textContent = text;
  detail.dataset.error = String(error);
}

function render() {
  panel.dataset.state = state || "unknown";
  stateText.textContent = { on: "DCG 已开启", off: "DCG 已关闭 · 原厂相机链路", partial: "DCG 状态需恢复" }[state] || "状态未知";
  for (const button of buttons) {
    const selected = button.dataset.command === state;
    if (button.dataset.command !== "restart") {
      button.setAttribute("aria-pressed", String(selected));
    }
    button.disabled = busy || !ready || selected;
  }
}

async function readState() {
  const output = await run("status");
  state = /^STATE=(on|off|partial)$/m.exec(output)?.[1];
  ready = Boolean(state);
}

async function refresh() {
  if (busy) return;
  busy = true;
  try {
    await readState();
    if (!ready) message("无法读取 DCG 状态。", true);
  } catch (error) {
    ready = false;
    message(error.message, true);
  } finally {
    busy = false;
    render();
  }
}

async function change(command) {
  if (busy || !ready) return;
  busy = true;
  message("正在等待相机服务就绪…");
  render();
  try {
    await run(command);
    await readState();
    message(command === "off" ? "已恢复原厂相机链路。" : "相机服务已启动。");
  } catch (error) {
    try {
      await readState();
    } catch {
      ready = false;
    }
    message(error.message, true);
  } finally {
    busy = false;
    render();
  }
}

for (const button of buttons) {
  button.addEventListener("click", () => change(button.dataset.command));
}
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh();
});
refresh();
