-- Load through mGBA's Scripting console. Uses game input and read-only memory.
-- API: https://mgba.io/docs/scripting.html (mGBA 0.10+).
assert(emu, "Load a ROM before loading this script")

if KiraControl and KiraControl.stop then
    KiraControl.stop()
end

KiraControl = {}
local control = KiraControl
local mask = 0
local remaining = 0
local stopped = false
local ids = {}
local keys = { A=0, B=1, SELECT=2, START=3, RIGHT=4, LEFT=5, UP=6, DOWN=7, R=8, L=9 }
local layouts = {
    ["AGB-AXVE"] = {count=0x03004350, party=0x03004360},
    ["AGB-AXPE"] = {count=0x03004350, party=0x03004360},
    ["AGB-BPEE"] = {count=0x020244E9, party=0x020244EC},
    ["AGB-BPRE"] = {count=0x02024029, party=0x02024284},
    ["AGB-BPGE"] = {count=0x02024029, party=0x02024284},
}

function control.status()
    local code = emu:getGameCode()
    local layout = layouts[code]
    assert(layout, "Unsupported game code")
    console:log(string.format("game=%s frame=%d party_count=%d pending_frames=%d",
        code, emu:currentFrame(), emu:read8(layout.count), remaining))
end

function control.press(button, frames)
    assert(not stopped, "Control script is stopped; reload it")
    assert(remaining == 0, "A pulse is already active")
    local key = keys[button]
    assert(key, "Unknown GBA button")
    frames = frames or 4
    assert(frames >= 1 and frames <= 120 and frames % 1 == 0, "Use 1 to 120 whole frames")
    mask = 1 << key
    remaining = frames
    console:log(string.format("Input %s for %d frames", button, frames))
end

function control.stop()
    mask = 0
    remaining = 0
    stopped = true
    emu:setKeys(0)
    for _, id in ipairs(ids) do
        callbacks:remove(id)
    end
end

-- Qt can overwrite a one-off setKeys call while polling host input. Reapply
-- the requested mask immediately before the core reads its input register.
ids[#ids + 1] = callbacks:add("keysRead", function()
    if remaining > 0 then
        emu:setKeys(mask)
    end
end)
ids[#ids + 1] = callbacks:add("frame", function()
    if remaining > 0 then
        remaining = remaining - 1
        if remaining == 0 then
            emu:setKeys(0)
            console:log("Input released")
        end
    end
end)
console:log("KiraControl ready. Call KiraControl.press('A') or KiraControl.status().")
control.status()
