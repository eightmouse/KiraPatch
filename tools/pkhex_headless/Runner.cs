using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text.Json;
using PKHeX.Core;

namespace KiraPatch.Validation;

public static class Runner
{
    public static string Check(string requestPath)
    {
        using var request = JsonDocument.Parse(File.ReadAllBytes(requestPath));
        var root = request.RootElement;
        if (root.GetProperty("schema_version").GetInt32() != 1)
            throw new InvalidDataException("Unsupported request schema.");
        string game = root.GetProperty("game").GetString()!;
        var (version, table) = game switch
        {
            "ruby" => (GameVersion.R, PersonalTable.RS),
            "sapphire" => (GameVersion.S, PersonalTable.RS),
            "emerald" => (GameVersion.E, PersonalTable.E),
            "firered" => (GameVersion.FR, PersonalTable.FR),
            "leafgreen" => (GameVersion.LG, PersonalTable.LG),
            _ => throw new InvalidDataException("Unsupported game."),
        };
        var results = new List<object>();
        foreach (var input in root.GetProperty("specimens").EnumerateArray())
        {
            byte[] data = Convert.FromBase64String(input.GetProperty("normalized_base64").GetString()!);
            if (data.Length != 100)
                throw new InvalidDataException("Expected 100 normalized party bytes.");
            // Copy canonical plaintext to a fresh object, bypassing automatic
            // encryption-format guessing. Never refresh checksums or repair fields.
            var pk = new PK3();
            data.AsSpan().CopyTo(pk.Data);
            if (!pk.ChecksumValid)
                throw new InvalidDataException("Normalized checksum mismatch.");
            var analysis = new LegalityAnalysis(pk, table, StorageSlotType.Party);
            bool contextMatches = pk.Version == version;
            bool structureValid = pk.Valid && pk.FlagHasSpecies && !pk.FlagIsBadEgg
                && pk.Species is > 0 and <= 386 && pk.Data[84] is >= 1 and <= 100;
            var checks = new List<object>();
            foreach (var check in analysis.Results)
                checks.Add(new { valid = check.Valid, severity = check.Judgement.ToString(),
                    identifier = check.Identifier.ToString(), code = check.Result.ToString() });
            var enc = analysis.EncounterMatch;
            results.Add(new {
                slot = input.GetProperty("slot").GetInt32(),
                source_sha256 = input.GetProperty("source_sha256").GetString(),
                normalized_sha256 = Convert.ToHexString(SHA256.HashData(data)).ToLowerInvariant(),
                status = !analysis.Parsed ? "error" : analysis.Valid && contextMatches && structureValid ? "legal" : "invalid",
                parsed = analysis.Parsed, valid = analysis.Valid && contextMatches && structureValid,
                structure_valid = structureValid,
                context_matches = contextMatches, game_version = pk.Version.ToString(),
                pid = $"0x{pk.PID:X8}", species = pk.Species, is_shiny = pk.IsShiny,
                encounter_type = enc.GetType().Name, encounter_species = enc.Species,
                checks, report = analysis.Report("en", true),
            });
        }
        if (results.Count == 0)
            throw new InvalidDataException("An empty batch cannot pass.");
        var assembly = typeof(PK3).Assembly;
        return JsonSerializer.Serialize(new {
            schema_version = 1, engine_version = assembly.GetName().Version!.ToString(),
            engine_sha256 = Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(assembly.Location))).ToLowerInvariant(),
            results,
        });
    }
}
