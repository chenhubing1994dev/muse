// grace/xuanji_grace_elixir_forge.grace — 璇玑 · Grace 0.3.8 《丹炉祭炼》作品匣灵材成丹审计原生引擎 (34th Grace ELF · Module #123)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-elixir-forge <dir>

use std.sys
use std.fs
use std.time
use std.collections

fn json_escape(s: str) -> str {
    let n = s.len()
    var out = ""
    var i: i64 = 0
    while i < n {
        let ch = s.byte_at(i)
        if ch == 34 {
            out = "$out\\\""
        } else if ch == 92 {
            out = "$out\\\\"
        } else if ch >= 32 {
            let sub = s.slice(i, i + 1)
            out = "$out$sub"
        }
        i = i + 1
    }
    out
}

fn ends_with_ci(s: str, ext: str) -> bool {
    let sl = s.len()
    let el = ext.len()
    if sl < el { return false }
    var i: i64 = 0
    while i < el {
        var a = s.byte_at(sl - el + i)
        var b = ext.byte_at(i)
        if a >= 65 && a <= 90 { a = a + 32 }
        if b >= 65 && b <= 90 { b = b + 32 }
        if a != b { return false }
        i = i + 1
    }
    true
}

fn walk_files(dir: str, mut files: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    let n = entries.len()
    var i: i64 = 0
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 && name.byte_at(0) != 46 {
            let full = "$dir/$name"
            if fs.is_dir(full) {
                walk_files(full, mut files)
            } else {
                files.push(full)
            }
        }
        i = i + 1
    }
}

fn main() -> i64 with fs.Read {
    let t0 = time.unix_ms()
    let argc = sys.argc()
    let target_dir = if argc > 1 { sys.arg(1) } else { "." }

    var files = StrVec.new()
    walk_files(target_dir, mut files)

    let nf = files.len()
    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var pure_materials: i64 = 0
    var impurity_count: i64 = 0
    var essence_count: i64 = 0

    var i: i64 = 0
    while i < nf {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if sz == 0 || ends_with_ci(p, ".tmp") || ends_with_ci(p, ".bak") || ends_with_ci(p, ".zip") || ends_with_ci(p, ".log") {
                impurity_count = impurity_count + 1
            } else {
                pure_materials = pure_materials + 1
                if sz >= 4096 {
                    essence_count = essence_count + 1
                }
            }
        }
        i = i + 1
    }

    let total_kb = total_bytes / 1024
    var purity_pct: i64 = 100
    if total_files > 0 {
        purity_pct = (pure_materials * 100) / total_files
    }

    var elixir_grade = "初凝培元丹"
    var furnace_heat = "文火温养"
    var artifact_slot = "太极拂尘"

    if purity_pct >= 98 && essence_count >= 50 {
        elixir_grade = "九转极品金丹"
        furnace_heat = "三昧真火"
        artifact_slot = "本命飞剑"
    } else if purity_pct >= 92 && essence_count >= 15 {
        elixir_grade = "七转上品灵丹"
        furnace_heat = "武火淬炼"
        artifact_slot = "山海玉印"
    } else if purity_pct >= 80 && total_files > 0 {
        elixir_grade = "五转中品玄丹"
        furnace_heat = "文武双火"
        artifact_slot = "混元宝鼎"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalKb\":$total_kb,\"pureMaterials\":$pure_materials,\"impurityCount\":$impurity_count,\"essenceCount\":$essence_count,\"purityPct\":$purity_pct,\"elixirGrade\":\"$elixir_grade\",\"furnaceHeat\":\"$furnace_heat\",\"artifactSlot\":\"$artifact_slot\",\"elapsedMs\":$elapsed}")
    0
}
