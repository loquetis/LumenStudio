namespace LumenStudio.Core;

public static class Formatters
{
    public static string Hms(double seconds)
    {
        if (double.IsNaN(seconds) || seconds < 0) seconds = 0;
        var total = (int)Math.Round(seconds);
        var h = total / 3600;
        var m = (total % 3600) / 60;
        var s = total % 60;
        return h > 0 ? $"{h}:{m:00}:{s:00}" : $"{m:00}:{s:00}";
    }

    public static string Timing(JobDto job)
    {
        if (job.ElapsedSeconds <= 0 && job.StartedAt is null or 0)
            return "—";
        return Hms(job.ElapsedSeconds);
    }

    public static string GpuLabel(GpuDto? gpu)
    {
        if (gpu == null || !gpu.Available) return "GPU n/a";
        return $"GPU {gpu.VramUsedGb:0.00} / {gpu.VramTotalGb:0.00} GB";
    }

    public static string MediaKind(AssetDto asset)
    {
        if (!string.IsNullOrWhiteSpace(asset.MediaKind)) return asset.MediaKind!;
        var ext = Path.GetExtension(asset.Path).ToLowerInvariant();
        return ext switch
        {
            ".png" or ".jpg" or ".jpeg" or ".webp" or ".gif" => "image",
            ".mp4" or ".webm" or ".mov" => "video",
            ".wav" or ".mp3" or ".flac" or ".ogg" => "audio",
            ".txt" or ".srt" or ".json" or ".md" => "text",
            _ => "file",
        };
    }
}
