(function () {
  const stage = document.querySelector("#siri-stage");
  const surface = document.querySelector("#siri-surface");
  const backdrop = document.querySelector("#siri-backdrop");
  const canvas = document.querySelector("#siri-canvas");
  const hitTarget = document.querySelector("#siri-hit-target");
  const control = document.querySelector("#siri-control");
  const status = document.querySelector("#siri-status");
  const dialog = document.querySelector("#siri-dialog");
  const askForm = document.querySelector("#siri-ask");
  const askInput = document.querySelector("#siri-input");
  const answer = document.querySelector("#siri-answer");
  const renderer = new window.SiriRenderer(canvas);
  const state = new window.SiriState();
  const meter = new window.SiriAudioMeter();
  const LONG_PRESS_MS = 360;
  const DRAG_THRESHOLD = 7;
  const ORB_RADIUS = 84;
  const HOME_SNAP_RADIUS = 44;
  const THROW_MIN_SPEED = 110;
  const THROW_MAX_SPEED = 1800;
  const THROW_DAMPING = 4.2;
  const BOUNCE_FACTOR = -0.38;
  const DEFAULT_REPLY = "这是 About 页面中的交互占位回复，后端知识库尚未接入。";
  let releaseTimer = 0;
  let pressTimer = 0;
  let pointerId = null;
  let clickArmed = false;
  let dragging = false;
  let startX = 0;
  let startY = 0;
  let originX = 0;
  let originY = 0;
  let offsetX = 0;
  let offsetY = 0;
  let velX = 0;
  let velY = 0;
  let lastMoveX = 0;
  let lastMoveY = 0;
  let lastMoveTime = 0;
  let throwing = false;
  let snappingHome = false;
  let lastFrame = performance.now();
  let startTime = performance.now();
  const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  window.SIRI_RENDERER = renderer;
  window.SIRI_STATE = state;

  function responsiveDialogWidth() {
    const width = canvas.clientWidth || 460;
    const maxWidth = Math.max(1, width - 48);
    const tuned = window.SIRI_PARAMS && typeof window.SIRI_PARAMS.dialogWidth === "number"
      ? window.SIRI_PARAMS.dialogWidth
      : 460;
    const responsive = Math.min(Math.max(width * 0.44, 320), 560, maxWidth);
    return tuned === 460 ? responsive : Math.min(Math.max(tuned, 260), maxWidth);
  }

  function syncDialogLayout() {
    surface.style.setProperty("--dialog-inline", `${responsiveDialogWidth()}px`);
    const params = window.SIRI_PARAMS;
    if (params && typeof params.caretGlowSize === "number") {
      surface.style.setProperty("--caret-glow-size", `${params.caretGlowSize}px`);
    }
    if (params && typeof params.caretGlowAlpha === "number") {
      surface.style.setProperty("--caret-glow-alpha", `${params.caretGlowAlpha}`);
    }
  }

  function syncBackdropLayout(layout) {
    if (!layout) return;
    const dpr = renderer.dpr;
    const width = (layout.panelSize[0] - layout.margin * 2) / dpr;
    const height = (layout.panelSize[1] - layout.margin * 2) / dpr;
    [backdrop, hitTarget].forEach((element) => {
      element.style.left = `${(layout.panelOrigin[0] + layout.margin) / dpr}px`;
      element.style.top = `${(layout.panelOrigin[1] + layout.margin) / dpr}px`;
      element.style.width = `${width}px`;
      element.style.height = `${height}px`;
      element.style.borderRadius = `${layout.cornerRadius / dpr}px`;
    });
  }

  function setMessage(text, hiddenText) {
    control.textContent = text;
    status.textContent = hiddenText || text;
    control.dataset.active = String(state.mode !== "idle");
  }

  function setDialog(mode, text) {
    if (mode === "idle" && dialog.contains(document.activeElement)) {
      document.activeElement.blur();
    }
    dialog.dataset.mode = mode;
    dialog.setAttribute("aria-hidden", String(mode === "idle"));
    stage.dataset.dialogOpen = String(mode !== "idle");
    answer.textContent = text || "";
  }

  function closeDialog() {
    window.clearTimeout(releaseTimer);
    meter.stop();
    state.select("idle");
    state.setPressed(false);
    setDialog("idle");
    setMessage("Hold to speak", "Idle. Drag the orb to reposition it.");
  }

  function openAsk() {
    window.clearTimeout(releaseTimer);
    meter.stop();
    state.select("dialog");
    state.setPressed(false);
    setDialog("ask");
    setMessage("Close", "Ask mode.");
    window.setTimeout(() => askInput.focus({ preventScroll: true }), 180);
  }

  function openReply(text) {
    state.select("dialog");
    state.setPressed(false);
    setDialog("reply", text);
    setMessage("Ask again", "Reply shown.");
  }

  function enterThinking(replyText) {
    meter.stop();
    state.select("thinking");
    state.setPressed(false);
    setDialog("idle");
    setMessage("Thinking...", "Thinking.");
    window.clearTimeout(releaseTimer);
    releaseTimer = window.setTimeout(() => openReply(replyText || DEFAULT_REPLY), 1200);
  }

  async function enterListening() {
    if (state.mode === "listening" || dragging) return;
    window.clearTimeout(releaseTimer);
    setDialog("idle");
    state.select("listening");
    state.setPressed(true);
    setMessage("Release to send", "Listening.");
    await meter.start();
  }

  function cancelListeningForDrag() {
    if (state.mode !== "listening") return;
    meter.stop();
    state.select("idle");
    state.setPressed(false);
    setMessage("Hold to speak", "Dragging the orb.");
  }

  function getOffsetBounds() {
    const rect = stage.getBoundingClientRect();
    const centerX = rect.left + rect.width * 0.5;
    const centerY = rect.top + rect.height * 0.5;
    return {
      minX: ORB_RADIUS - centerX,
      maxX: window.innerWidth - ORB_RADIUS - centerX,
      minY: ORB_RADIUS - centerY,
      maxY: window.innerHeight - ORB_RADIUS - centerY,
    };
  }

  function syncHomeIndicators() {
    const dist = Math.hypot(offsetX, offsetY);
    stage.dataset.orbAway = String(dist > 28);
    stage.dataset.orbNearHome = String(dragging && dist < HOME_SNAP_RADIUS);
  }

  function applyOffset(x, y) {
    const b = getOffsetBounds();
    offsetX = Math.max(b.minX, Math.min(b.maxX, x));
    offsetY = Math.max(b.minY, Math.min(b.maxY, y));
    surface.style.setProperty("--orb-x", `${offsetX}px`);
    surface.style.setProperty("--orb-y", `${offsetY}px`);
    syncHomeIndicators();
  }

  function startSnapHome() {
    throwing = false;
    if (reducedMotion()) {
      velX = 0;
      velY = 0;
      snappingHome = false;
      applyOffset(0, 0);
      return;
    }
    snappingHome = true;
  }

  function stepOrbPhysics(dt) {
    if (dragging || state.mode === "dialog") return;
    if (snappingHome) {
      const k = 150;
      const d = 18;
      velX += (-offsetX * k - velX * d) * dt;
      velY += (-offsetY * k - velY * d) * dt;
      offsetX += velX * dt;
      offsetY += velY * dt;
      if (Math.hypot(offsetX, offsetY) < 0.45 && Math.hypot(velX, velY) < 4) {
        offsetX = 0;
        offsetY = 0;
        velX = 0;
        velY = 0;
        snappingHome = false;
      }
      surface.style.setProperty("--orb-x", `${offsetX}px`);
      surface.style.setProperty("--orb-y", `${offsetY}px`);
      syncHomeIndicators();
      return;
    }
    if (!throwing) return;
    const b = getOffsetBounds();
    let nx = offsetX + velX * dt;
    let ny = offsetY + velY * dt;
    if (nx < b.minX) {
      nx = b.minX;
      velX *= BOUNCE_FACTOR;
    } else if (nx > b.maxX) {
      nx = b.maxX;
      velX *= BOUNCE_FACTOR;
    }
    if (ny < b.minY) {
      ny = b.minY;
      velY *= BOUNCE_FACTOR;
    } else if (ny > b.maxY) {
      ny = b.maxY;
      velY *= BOUNCE_FACTOR;
    }
    const damp = Math.exp(-THROW_DAMPING * dt);
    velX *= damp;
    velY *= damp;
    offsetX = nx;
    offsetY = ny;
    if (Math.hypot(velX, velY) < 12) {
      velX = 0;
      velY = 0;
      throwing = false;
    }
    surface.style.setProperty("--orb-x", `${offsetX}px`);
    surface.style.setProperty("--orb-y", `${offsetY}px`);
    syncHomeIndicators();
  }

  function beginPress(event, canDrag) {
    if (pointerId !== null || dialog.contains(event.target)) return;
    event.preventDefault();
    throwing = false;
    snappingHome = false;
    velX = 0;
    velY = 0;
    pointerId = event.pointerId;
    clickArmed = true;
    dragging = false;
    startX = event.clientX;
    startY = event.clientY;
    lastMoveX = event.clientX;
    lastMoveY = event.clientY;
    lastMoveTime = performance.now();
    originX = offsetX;
    originY = offsetY;
    if (canDrag) hitTarget.setPointerCapture(pointerId);
    window.clearTimeout(pressTimer);
    pressTimer = window.setTimeout(() => {
      clickArmed = false;
      enterListening();
    }, LONG_PRESS_MS);
  }

  function movePress(event) {
    if (event.pointerId !== pointerId) return;
    const dx = event.clientX - startX;
    const dy = event.clientY - startY;
    if (!dragging && Math.hypot(dx, dy) >= DRAG_THRESHOLD) {
      dragging = true;
      clickArmed = false;
      window.clearTimeout(pressTimer);
      cancelListeningForDrag();
      surface.dataset.dragging = "true";
      stage.dataset.orbMoved = "true";
      status.textContent = "Dragging the complete canvas surface.";
    }
    if (dragging) {
      const now = performance.now();
      const dt = Math.max(0.008, (now - lastMoveTime) / 1000);
      const instX = (event.clientX - lastMoveX) / dt;
      const instY = (event.clientY - lastMoveY) / dt;
      velX = velX * 0.45 + instX * 0.55;
      velY = velY * 0.45 + instY * 0.55;
      lastMoveX = event.clientX;
      lastMoveY = event.clientY;
      lastMoveTime = now;
      applyOffset(originX + dx, originY + dy);
    }
  }

  function endPress(event) {
    if (event.pointerId !== pointerId) return;
    window.clearTimeout(pressTimer);
    if (hitTarget.hasPointerCapture(pointerId)) hitTarget.releasePointerCapture(pointerId);
    pointerId = null;
    delete surface.dataset.dragging;
    if (dragging) {
      dragging = false;
      const idleMs = performance.now() - lastMoveTime;
      if (idleMs > 85) {
        velX = 0;
        velY = 0;
      }
      const distHome = Math.hypot(offsetX, offsetY);
      const speed = Math.hypot(velX, velY);
      if (distHome < HOME_SNAP_RADIUS) {
        startSnapHome();
        status.textContent = "Idle. Orb returned home.";
      } else if (!reducedMotion() && speed > THROW_MIN_SPEED) {
        if (speed > THROW_MAX_SPEED) {
          const s = THROW_MAX_SPEED / speed;
          velX *= s;
          velY *= s;
        }
        throwing = true;
        status.textContent = "Idle. Orb gliding.";
      } else {
        velX = 0;
        velY = 0;
        syncHomeIndicators();
        status.textContent = "Idle. Orb repositioned.";
      }
    } else if (state.mode === "listening") {
      enterThinking(DEFAULT_REPLY);
    } else if (clickArmed) {
      if (state.mode === "dialog") closeDialog();
      else openAsk();
    }
    clickArmed = false;
  }

  function frame() {
    const now = performance.now();
    const dt = Math.min(0.05, (now - lastFrame) / 1000);
    lastFrame = now;
    stepOrbPhysics(dt);
    const audio = meter.sample();
    const channels = state.step(dt, audio);
    channels.audio = audio;
    renderer.setFrame(channels, (now - startTime) / 1000);
    syncBackdropLayout(renderer.render());
    requestAnimationFrame(frame);
  }

  askForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const question = askInput.value.trim();
    if (!question) return;
    askInput.blur();
    enterThinking(`关于“${question}”：${DEFAULT_REPLY}`);
  });
  ["pointerdown", "pointerup"].forEach((type) => {
    dialog.addEventListener(type, (event) => event.stopPropagation());
  });
  hitTarget.addEventListener("pointerdown", (event) => beginPress(event, true));
  hitTarget.addEventListener("pointermove", movePress);
  control.addEventListener("pointerdown", (event) => beginPress(event, false));
  stage.addEventListener("dblclick", (event) => {
    if (dialog.contains(event.target) || control.contains(event.target)) return;
    if (Math.hypot(offsetX, offsetY) < 4) return;
    startSnapHome();
    status.textContent = "Orb returned home.";
  });
  window.addEventListener("pointerup", endPress);
  window.addEventListener("pointercancel", (event) => {
    if (event.pointerId !== pointerId) return;
    window.clearTimeout(pressTimer);
    cancelListeningForDrag();
    pointerId = null;
    clickArmed = false;
    dragging = false;
    delete surface.dataset.dragging;
  });
  hitTarget.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && state.mode === "dialog") closeDialog();
    if ((event.code === "Space" || event.code === "Enter") && !event.repeat && state.mode !== "dialog") {
      event.preventDefault();
      enterListening();
    }
  });
  hitTarget.addEventListener("keyup", (event) => {
    if ((event.code === "Space" || event.code === "Enter") && state.mode === "listening") {
      event.preventDefault();
      enterThinking(DEFAULT_REPLY);
    }
  });
  window.addEventListener("resize", () => {
    applyOffset(offsetX, offsetY);
    syncDialogLayout();
  }, { passive: true });
  window.addEventListener("siri-params-change", syncDialogLayout);

  function setupHintEntrance() {
    if (!stage || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    if (!("IntersectionObserver" in window)) return;
    stage.dataset.hintArmed = "true";
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        stage.dataset.hintIn = "true";
        observer.disconnect();
      }
    }, { threshold: 0.45 });
    observer.observe(stage);
  }

  setupHintEntrance();

  renderer.init().then(() => {
    syncDialogLayout();
    setDialog("idle");
    setMessage("Hold to speak", "Idle. Drag the orb to reposition it.");
    startTime = performance.now();
    lastFrame = startTime;
    frame();
  }).catch((error) => {
    setMessage("WebGL unavailable", "WebGL renderer failed.");
    status.textContent = error.message;
    console.error(error);
  });
})();
