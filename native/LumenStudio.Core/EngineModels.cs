using System.Text.Json.Serialization;

namespace LumenStudio.Core;

public sealed class HealthDto
{
    public bool Ok { get; set; }
    public string Version { get; set; } = "";
    public string Name { get; set; } = "";
}

public sealed class GpuDto
{
    public bool Available { get; set; }
    [JsonPropertyName("vram_used_gb")] public double VramUsedGb { get; set; }
    [JsonPropertyName("vram_total_gb")] public double VramTotalGb { get; set; }
    [JsonPropertyName("load_percent")] public double LoadPercent { get; set; }
}

public sealed class JobDto
{
    public int Id { get; set; }
    public string Kind { get; set; } = "";
    public string Title { get; set; } = "";
    public string Status { get; set; } = "";
    public string? Model { get; set; }
    public double Progress { get; set; }
    [JsonPropertyName("estimate_seconds")] public double EstimateSeconds { get; set; }
    [JsonPropertyName("elapsed_seconds")] public double ElapsedSeconds { get; set; }
    [JsonPropertyName("remaining_seconds")] public double RemainingSeconds { get; set; }
    [JsonPropertyName("parent_id")] public int? ParentId { get; set; }
    [JsonPropertyName("started_at")] public double? StartedAt { get; set; }
    [JsonPropertyName("output_paths")] public List<string> OutputPaths { get; set; } = new();
    [JsonPropertyName("stage_message")] public string? StageMessage { get; set; }
    public string? Error { get; set; }
}

public sealed class QueueDto
{
    public bool Paused { get; set; }
    public List<JobDto> Jobs { get; set; } = new();
    public JobDto? Running { get; set; }
    [JsonPropertyName("queued_count")] public int QueuedCount { get; set; }
}

public sealed class AssetDto
{
    public int Id { get; set; }
    public string Kind { get; set; } = "";
    public string Path { get; set; } = "";
    public string? Prompt { get; set; }
    public string? Model { get; set; }
    public string? Label { get; set; }
    [JsonPropertyName("media_kind")] public string? MediaKind { get; set; }
    public int? Seed { get; set; }
    [JsonPropertyName("project_id")] public int? ProjectId { get; set; }
    [JsonPropertyName("created_at")] public double CreatedAt { get; set; }
}

public sealed class SceneDraft
{
    public string Id { get; set; } = "";
    public string Heading { get; set; } = "";
    public string Text { get; set; } = "";
    public string VisualPrompt { get; set; } = "";
    public double Duration { get; set; } = 4;
    public string OnScreenText { get; set; } = "";
}

public sealed class ModelDto
{
    public int Id { get; set; }
    public string Name { get; set; } = "";
    public string Type { get; set; } = "";
    public string Path { get; set; } = "";
    [JsonPropertyName("size_gb")] public double? SizeGb { get; set; }
    public string? Drive { get; set; }
    public string Status { get; set; } = "";
}

public sealed class LogDto
{
    public string Message { get; set; } = "";
    public string Source { get; set; } = "";
    public string Level { get; set; } = "";
    [JsonPropertyName("local_time")] public string LocalTime { get; set; } = "";
}

public sealed class ProjectDto
{
    public int Id { get; set; }
    public string Name { get; set; } = "";
    public string? Kind { get; set; }
    [JsonPropertyName("asset_count")] public int AssetCount { get; set; }
    public List<AssetDto> Assets { get; set; } = new();
}
