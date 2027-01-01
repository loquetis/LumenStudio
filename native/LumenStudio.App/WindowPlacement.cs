using System.IO;
using System.Text.Json;
using System.Windows;

namespace LumenStudio.App;

public static class WindowPlacement
{
    private static string StorePath => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
        "LumenStudio", "window.json");

    public static void Restore(Window window)
    {
        try
        {
            if (!File.Exists(StorePath)) return;
            var data = JsonSerializer.Deserialize<Placement>(File.ReadAllText(StorePath));
            if (data == null) return;
            if (data.Width > 400) window.Width = data.Width;
            if (data.Height > 300) window.Height = data.Height;
            window.Left = data.Left;
            window.Top = data.Top;
            if (data.Maximized) window.WindowState = WindowState.Maximized;
        }
        catch
        {
            // Ignore a corrupt placement file and use the default size.
        }
    }

    public static void Save(Window window)
    {
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(StorePath)!);
            var bounds = window.WindowState == WindowState.Normal
                ? new Rect(window.Left, window.Top, window.Width, window.Height)
                : window.RestoreBounds;
            var data = new Placement
            {
                Left = bounds.Left,
                Top = bounds.Top,
                Width = bounds.Width,
                Height = bounds.Height,
                Maximized = window.WindowState == WindowState.Maximized,
            };
            File.WriteAllText(StorePath, JsonSerializer.Serialize(data));
        }
        catch
        {
            // Placement is optional.
        }
    }

    private sealed class Placement
    {
        public double Left { get; set; }
        public double Top { get; set; }
        public double Width { get; set; }
        public double Height { get; set; }
        public bool Maximized { get; set; }
    }
}
