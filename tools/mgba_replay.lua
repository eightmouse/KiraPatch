-- Bounded hardware replay. Inputs and reads only; no RNG/Pokemon memory writes.
return function(config)
    assert(emu, "Load the isolated session ROM first")
    assert(not KiraReplay or KiraReplay.finished, "A replay is already active")
    if KiraControl and KiraControl.stop then KiraControl.stop() end
    local control = {finished=false}
    KiraReplay = control
    local ids, index, start = {}, 1, 0
    local function stop()
        control.finished = true
        emu:setKeys(0)
        for _, id in ipairs(ids) do callbacks:remove(id) end
    end
    control.stop = stop
    local function quoted(value)
        return '"' .. tostring(value):gsub('[%z\1-\31\\"]', function(c)
            return string.format("\\u%04x", string.byte(c))
        end) .. '"'
    end
    local function write(name, data)
        local path = config.output .. "/" .. name
        local old = io.open(path, "rb")
        if old then old:close(); error("Refusing to overwrite replay evidence") end
        local f = assert(io.open(path, "wb")); f:write(data); f:close()
    end
    local function failed(error)
        stop()
        write("capture.json", '{"schema_version":1,"status":"error","error":' .. quoted(error) .. '}')
        console:error(tostring(error))
    end
    local function protected(fn)
        return function()
            local ok, message = pcall(fn)
            if not ok then failed(message) end
        end
    end
    local function arm()
        assert(emu:loadStateFile(config.checkpoint), "Checkpoint load failed")
        assert(emu:read8(config.count) == config.before_count, "Unexpected pre-generation party count")
        start = emu:currentFrame()
        emu:setKeys(0)
    end
    local ok, message = pcall(function()
        assert(emu:getGameCode() == config.game_code, "Loaded ROM game code mismatch")
        assert(emu:romSize() == config.rom_size, "Loaded ROM size mismatch")
        local checksum = emu:checksum(0)
        assert(type(checksum) == "string" and #checksum == 4, "Unsupported CRC32 API response")
        -- mGBA's scripting bridge explicitly returns CRC32 in big-endian order.
        assert(string.unpack(">I4", checksum) == config.rom_crc32, "Loaded ROM CRC32 mismatch")
        arm()
        ids[#ids+1] = callbacks:add("keysRead", protected(function()
            local elapsed = (emu:currentFrame() - start) & 0xFFFFFFFF
            local mask = 0
            for _, event in ipairs(config.inputs) do
                if elapsed >= event.frame and elapsed < event.frame + event.hold then
                    mask = mask | event.mask
                end
            end
            emu:setKeys(mask)
        end))
        ids[#ids+1] = callbacks:add("frame", protected(function()
            local elapsed = (emu:currentFrame() - start) & 0xFFFFFFFF
            if elapsed < config.capture_frame then return end
            assert(elapsed == config.capture_frame, "Missed the exact capture frame")
            local count = emu:read8(config.count)
            assert(count == config.after_count, "Unexpected delivered party count")
            local ime = emu:read16(0x04000208)
            assert(ime == config.expected_ime, "Interrupt state was not restored as expected")
            for slot=1,count do
                write(string.format("replay_%02d_party_%02d.pk3", index, slot),
                    emu:readRange(config.party + (slot-1)*100, 100))
            end
            index = index + 1
            if index > config.repetitions then
                stop()
                write("capture.json", string.format(
                    '{"schema_version":1,"status":"captured","rom_crc32":"0x%08X","repetitions":%d,"party_count":%d,"capture_frame":%d,"ime_after":%d}',
                    config.rom_crc32, config.repetitions, count, elapsed, ime))
                console:log("Bounded replay complete; controls released")
            else
                arm()
            end
        end))
    end)
    if not ok then failed(message) end
end
