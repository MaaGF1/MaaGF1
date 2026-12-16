// tools/hack/luna/hook.js

var State = {
	mode: "inject", 
	fakePos: { x: 0, y: 0 },
	hasFakePos: false,	// Only spoof after MAA explicitly syncs a position
	spoofUntil: 0,		// Spoofing is active briefly around MAA's injected input (when unlocked)
	lockUntil: 0,		// Task lock: MAA sends LOCK heartbeat while a task is running
	wheelBlockUntil: 0,	// Block physical wheel only while MAA is actively driving
	blockWheel: true,	// Allow disabling wheel blocking explicitly
	pendingWheel: 0,	// Store fake wheel delta to inject
	gameHwnd: null
};

// MAA sends MOVE right before posting the mouse messages. When no task lock is
// active, keep the fake position alive just long enough for the game UI thread
// to handle those messages, then fall back to the real cursor.
// While a task is running MAA sends a LOCK heartbeat, so spoofing stays active
// for the whole task and physical mouse activity is ignored; UNLOCK or a
// missed heartbeat (TTL) restores normal user control automatically.
var SPOOF_WINDOW_MS = 400;
var WHEEL_BLOCK_WINDOW_MS = 1500;
var LOCK_TTL_MS = 2000;

function isLocked() {
	return State.mode === "inject" && Date.now() <= State.lockUntil;
}

function isSpoofActive() {
	return State.mode === "inject" && State.hasFakePos && (Date.now() <= State.spoofUntil || isLocked());
}

// --- Constants ---
var RIM_TYPEMOUSE = 0;
var RI_MOUSE_WHEEL = 0x0400;

function debug_hook() {
	var user32 = Process.findModuleByName("user32.dll");
	if (!user32) user32 = Process.findModuleByName("User32.dll");
	if (!user32) {
		send({ type: 'error', stack: "user32.dll not found" });
		return;
	}

	var ptr_ScreenToClient = user32.findExportByName("ScreenToClient");
	var ptr_GetCursorPos = user32.findExportByName("GetCursorPos");
	var ptr_GetRawInputData = user32.findExportByName("GetRawInputData");

	// Helper: Get Pointer Size for struct offsets
	var ptrSize = Process.pointerSize; // 4 or 8

	// 1. Hook ScreenToClient (Coordinate Spoofing)
	if (ptr_ScreenToClient) {
		Interceptor.attach(ptr_ScreenToClient, {
			onEnter: function(args) {
				this.hwnd = args[0];
				this.lpPoint = args[1];
				if (State.gameHwnd === null) State.gameHwnd = this.hwnd;
			},
			onLeave: function(retval) {
			if (retval.toInt32() === 0) return;
				try {
					if (isSpoofActive()) {
						this.lpPoint.writeS32(parseInt(State.fakePos.x));
						this.lpPoint.add(4).writeS32(parseInt(State.fakePos.y));
					}
				} catch (e) {}
			}
		});
	}

	// 2. Hook GetCursorPos (Backup Coordinate Spoofing)
	if (ptr_GetCursorPos) {
		Interceptor.attach(ptr_GetCursorPos, {
			onEnter: function(args) { this.lpPoint = args[0]; },
			onLeave: function(retval) {
				if (retval.toInt32() === 0) return;
				try {
					if (isSpoofActive()) {
						this.lpPoint.writeS32(parseInt(State.fakePos.x));
						this.lpPoint.add(4).writeS32(parseInt(State.fakePos.y));
					}
				} catch (e) {}
			}
		});
	}

	if (ptr_GetRawInputData) {
		Interceptor.attach(ptr_GetRawInputData, {
			onEnter: function(args) {
				this.pData = args[2];
				this.uiCommand = args[1].toInt32(); // RID_INPUT = 0x10000003
			},
			onLeave: function(retval) {
				// Check success
				if (retval.toInt32() > 0 && this.pData.isNull() === false) {
					try {
						var dwType = this.pData.readU32();
						
						if (dwType === RIM_TYPEMOUSE) {
							var headerSize = (ptrSize === 8) ? 24 : 16;
							var rawMousePtr = this.pData.add(headerSize);
							
							// Check if we need to INJECT a fake wheel event
							if (State.pendingWheel !== 0) {
								// 1. Force flags to indicate wheel event
								// usButtonFlags offset = 4
								var currentFlags = rawMousePtr.add(4).readU16();
								rawMousePtr.add(4).writeU16(currentFlags | RI_MOUSE_WHEEL);
								
								// 2. Write the delta
								// usButtonData offset = 6
								rawMousePtr.add(6).writeU16(State.pendingWheel);
								
								// 3. Consume the event
								State.pendingWheel = 0;
								State.wheelBlockUntil = Date.now() + WHEEL_BLOCK_WINDOW_MS;
								
								// send({type: 'info', payload: "Injected Wheel RawInput"});
								return; // Skip the blocking logic below
							}

							var usButtonFlags = rawMousePtr.add(4).readU16();
							var dx = rawMousePtr.add(12).readS32();
							var dy = rawMousePtr.add(16).readS32();

							if (isLocked()) {
								// Task lock: suppress physical mouse movement/buttons/wheel in the
								// game process only, so the user can keep using the computer.
								rawMousePtr.add(4).writeU16(0);
								rawMousePtr.add(6).writeU16(0);
								rawMousePtr.add(12).writeS32(0);
								rawMousePtr.add(16).writeS32(0);
							} else {
								// Real physical mouse activity: hand control back to the user
								// immediately instead of waiting for the spoof timeout. MAA's
								// next MOVE command re-arms spoofing for its own click.
								if (usButtonFlags !== 0 || dx !== 0 || dy !== 0) {
									State.spoofUntil = 0;
								}

								// Block physical wheel only while MAA is actively driving
								if (State.blockWheel && Date.now() <= State.wheelBlockUntil) {
									if ((usButtonFlags & RI_MOUSE_WHEEL) === RI_MOUSE_WHEEL) {
										// Strip the wheel flag and zero the delta
										rawMousePtr.add(4).writeU16(usButtonFlags & ~RI_MOUSE_WHEEL);
										rawMousePtr.add(6).writeU16(0);
									}
								}
							}
						}
					} catch (e) {
						 // send({type: 'error', stack: "RawInput Error: " + e.message});
					}
				}
			}
		});
	}

	send({ type: 'info', payload: "Hooks installed: Pos(Spoof), Wheel(Block/Inject)" });
}

// ================= Message Processing =================
recv(function onMessage(message) {
	if (message.type === "UPDATE_POS") {
		var fx = Number(message.x);
		var fy = Number(message.y);
		if (isFinite(fx) && isFinite(fy)) {
			State.fakePos.x = fx;
			State.fakePos.y = fy;
			State.hasFakePos = true;
			var now = Date.now();
			State.spoofUntil = now + SPOOF_WINDOW_MS;
			State.wheelBlockUntil = now + WHEEL_BLOCK_WINDOW_MS;
		}
		if (message.seq !== undefined && message.seq !== null) {
			send({ type: 'ack', seq: message.seq });
		}
	}
	else if (message.type === "LOCK") {
		// Task running: keep spoofing active and ignore physical mouse input
		State.lockUntil = Date.now() + LOCK_TTL_MS;
		State.wheelBlockUntil = Date.now() + WHEEL_BLOCK_WINDOW_MS;
	}
	else if (message.type === "UNLOCK" || message.type === "RESET") {
		// Task stopped / MAA exited: drop lock, spoofing and wheel blocking
		State.lockUntil = 0;
		State.spoofUntil = 0;
		State.wheelBlockUntil = 0;
		State.pendingWheel = 0;
	}
	else if (message.type === "SIMULATE_WHEEL") {
		// Receive delta from Python
		State.pendingWheel = message.delta;
		State.wheelBlockUntil = Date.now() + WHEEL_BLOCK_WINDOW_MS;
		// send({ type: 'info', payload: "Pending Wheel: " + message.delta });
	}
	else if (message.type === "SET_WHEEL") {
		State.blockWheel = !message.enable;
		send({ type: 'info', payload: "Wheel Block: " + State.blockWheel });
	}
	recv(onMessage);
});

try {
	debug_hook();
} catch (e) {
	send({ type: 'error', stack: e.message });
}