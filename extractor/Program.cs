using CUE4Parse.Compression;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;
using CUE4Parse.UE4.Assets.Exports.StaticMesh;
using Newtonsoft.Json;

// usage: extractor <mode> <paks dir> <mappings.usmap> <work dir> [arg]
//   dump: write parts.json and meshes/*.obj into <work dir>
if (args.Length < 4) { Console.Error.WriteLine("usage: extractor dump|list|json <paks dir> <usmap> <work dir> [arg]"); return 2; }
var gameDir = args[1];
var workDir = args[3];
Directory.CreateDirectory(workDir);
var oodle = Path.Combine(workDir, OodleHelper.OODLE_NAME_CURRENT);
if (!File.Exists(oodle)) OodleHelper.DownloadOodleDll(ref oodle);
OodleHelper.Initialize(oodle);

var provider = new DefaultFileProvider(gameDir, SearchOption.TopDirectoryOnly, new VersionContainer(EGame.GAME_UE5_7));
provider.MappingsContainer = new CUE4Parse.MappingsProvider.Usmap.FileUsmapTypeMappingsProvider(args[2]);
provider.Initialize();
provider.SubmitKey(new FGuid(), new FAesKey(new byte[32]));
provider.PostMount();

var mode = args[0];
var extra = args.Length > 4 ? args[4] : null;
if (mode == "list")
{
    var filter = extra ?? "Adornment";
    foreach (var f in provider.Files.Keys.Where(k => k.Contains(filter, StringComparison.OrdinalIgnoreCase)).Order())
        Console.WriteLine(f);
}
else if (mode == "json")
{
    var exports = provider.LoadPackage(extra!).GetExports();
    Console.WriteLine(JsonConvert.SerializeObject(exports, Formatting.Indented));
}
else if (mode == "dump")
{
    // part data assets -> parts.json, every static mesh they use -> meshes/<name>.obj (raw UE units and axes)
    var outDir = workDir;
    Directory.CreateDirectory(Path.Combine(outDir, "meshes"));
    var parts = new Dictionary<string, object>();
    var meshPaths = new HashSet<string>();
    var assets = provider.Files.Keys.Where(k => k.Contains("/OreAndGem/Adornment/") && k.EndsWith(".uasset")).Order().ToList();
    Console.WriteLine($"reading {assets.Count} assets");
    foreach (var path in assets)
    {
        try
        {
            foreach (var e in provider.LoadPackage(path).GetExports())
            {
                if (e is UStaticMesh) meshPaths.Add(path);
                if (!e.ExportType.StartsWith("PDA_")) continue;
                var json = JsonConvert.SerializeObject(e);
                parts[e.Name] = JsonConvert.DeserializeObject(json)!;
            }
        }
        catch (Exception ex) { Console.Error.WriteLine($"skip {path}: {ex.Message}"); }
    }
    File.WriteAllText(Path.Combine(outDir, "parts.json"), JsonConvert.SerializeObject(parts, Formatting.Indented));

    // some parts point at meshes outside the Adornment folder (e.g. Maps/_GENERATED)
    var refs = System.Text.RegularExpressions.Regex.Matches(File.ReadAllText(Path.Combine(outDir, "parts.json")),
        "\"ObjectName\": \"StaticMesh'[^']+'\",\\s*\"ObjectPath\": \"/Game/([^\"]+)\\.\\d+\"");
    foreach (System.Text.RegularExpressions.Match m in refs)
    {
        var p = $"GCMC/Content/{m.Groups[1].Value}.uasset";
        if (provider.Files.ContainsKey(p)) meshPaths.Add(p);
        else Console.Error.WriteLine($"missing mesh {p}");
    }

    int ok = 0;
    foreach (var path in meshPaths.Order())
    {
        try
        {
            var mesh = provider.LoadPackage(path).GetExports().OfType<UStaticMesh>().First();
            var lod = mesh.RenderData?.LODs?.FirstOrDefault(l => l.PositionVertexBuffer != null);
            if (lod == null) { Console.Error.WriteLine($"no lod {path}"); continue; }
            using var w = new StreamWriter(Path.Combine(outDir, "meshes", mesh.Name + ".obj"));
            w.WriteLine($"# {path}");
            foreach (var v in lod.PositionVertexBuffer!.Verts)
                w.WriteLine(FormattableString.Invariant($"v {v.X} {v.Y} {v.Z}"));
            var ib = lod.IndexBuffer!;
            foreach (var sec in lod.Sections!)
                for (int i = sec.FirstIndex; i < sec.FirstIndex + sec.NumTriangles * 3; i += 3)
                    w.WriteLine($"f {ib[i] + 1} {ib[i + 1] + 1} {ib[i + 2] + 1}");
            ok++;
            if (ok % 25 == 0) Console.WriteLine($"meshes {ok}/{meshPaths.Count}");
        }
        catch (Exception ex) { Console.Error.WriteLine($"fail {path}: {ex.Message}"); }
    }
    Console.WriteLine($"{parts.Count} part assets, {ok}/{meshPaths.Count} meshes exported to {outDir}");
}
return 0;
