using CUE4Parse.Compression;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;
using CUE4Parse.UE4.Assets.Exports.StaticMesh;
using Newtonsoft.Json;

var gameDir = @"C:\Program Files (x86)\Steam\steamapps\common\Abyssal Lapidary\GCMC\Content\Paks";
var oodle = Path.Combine(AppContext.BaseDirectory, OodleHelper.OODLE_NAME_CURRENT);
if (!File.Exists(oodle)) OodleHelper.DownloadOodleDll(ref oodle);
OodleHelper.Initialize(oodle);

var provider = new DefaultFileProvider(gameDir, SearchOption.TopDirectoryOnly, new VersionContainer(EGame.GAME_UE5_7));
provider.MappingsContainer = new CUE4Parse.MappingsProvider.Usmap.FileUsmapTypeMappingsProvider(Path.Combine(AppContext.BaseDirectory, @"..\..\..\..\cache\Mappings.usmap"));
provider.Initialize();
provider.SubmitKey(new FGuid(), new FAesKey(new byte[32]));
provider.PostMount();

var mode = args.Length > 0 ? args[0] : "list";
if (mode == "list")
{
    var filter = args.Length > 1 ? args[1] : "Adornment";
    foreach (var f in provider.Files.Keys.Where(k => k.Contains(filter, StringComparison.OrdinalIgnoreCase)).Order())
        Console.WriteLine(f);
}
else if (mode == "json")
{
    var exports = provider.LoadPackage(args[1]).GetExports();
    Console.WriteLine(JsonConvert.SerializeObject(exports, Formatting.Indented));
}
else if (mode == "dump")
{
    // part data assets -> parts.json, every static mesh they use -> meshes/<name>.obj (raw UE units and axes)
    var outDir = args.Length > 1 ? args[1] : "cache";
    Directory.CreateDirectory(Path.Combine(outDir, "meshes"));
    var parts = new Dictionary<string, object>();
    var meshPaths = new HashSet<string>();
    var assets = provider.Files.Keys.Where(k => k.Contains("/OreAndGem/Adornment/") && k.EndsWith(".uasset")).Order().ToList();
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
        }
        catch (Exception ex) { Console.Error.WriteLine($"fail {path}: {ex.Message}"); }
    }
    Console.WriteLine($"{parts.Count} part assets, {ok}/{meshPaths.Count} meshes exported to {outDir}");
}
