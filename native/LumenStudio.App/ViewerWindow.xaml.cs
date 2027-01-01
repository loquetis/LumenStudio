using System.Diagnostics;
using System.IO;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using LibVLCSharp.Shared;
using LumenStudio.Core;
using NAudio.Wave;

namespace LumenStudio.App;

public partial class ViewerWindow : Window
{
    private readonly List<AssetDto> _items;
    private int _index;
    private readonly EngineClient _client;
    private LibVLC? _lib;
    private LibVLCSharp.Shared.MediaPlayer? _player;
    private bool _loop;
    private Point _panOrigin;
    private bool _panning;
    public AssetDto? Reused { get; private set; }

    public ViewerWindow(EngineClient client, List<AssetDto> items, int index)
    {
        InitializeComponent();
        _client = client;
        _items = items;
        _index = Math.Clamp(index, 0, Math.Max(0, items.Count - 1));
        Loaded += (_, _) => ShowCurrent();
        Closed += (_, _) => DisposePlayer();
    }

    private AssetDto Current => _items[_index];

    private void ShowCurrent()
    {
        if (_items.Count == 0) return;
        DisposePlayer();
        ImageScroll.Visibility = VideoView.Visibility = AudioPanel.Visibility = TextView.Visibility = Visibility.Collapsed;
        var kind = Formatters.MediaKind(Current);
        MetaLabel.Text = $"{Current.Label ?? Path.GetFileName(Current.Path)}  ·  {Current.Model}  ·  {kind}";
        Title = "Viewer · " + (Current.Label ?? Path.GetFileName(Current.Path));
        if (kind == "image") ShowImage();
        else if (kind is "video" or "audio") ShowMedia(kind == "audio");
        else ShowText();
    }

    private void ShowImage()
    {
        ImageScroll.Visibility = Visibility.Visible;
        var bmp = new BitmapImage();
        bmp.BeginInit();
        bmp.UriSource = new Uri(_client.MediaUrl(Current.Path));
        bmp.CacheOption = BitmapCacheOption.OnLoad;
        bmp.EndInit();
        ImageView.Source = bmp;
        ImageScale.ScaleX = ImageScale.ScaleY = 1;
    }

    private void ShowMedia(bool audio)
    {
        LibVLCSharp.Shared.Core.Initialize();
        _lib = new LibVLC();
        _player = new LibVLCSharp.Shared.MediaPlayer(_lib);
        VideoView.MediaPlayer = _player;
        if (audio)
        {
            AudioPanel.Visibility = Visibility.Visible;
            DrawWaveform(Current.Path);
        }
        else VideoView.Visibility = Visibility.Visible;
        using var media = new Media(_lib, new Uri(_client.MediaUrl(Current.Path)));
        _player.Play(media);
        _player.EndReached += (_, _) =>
        {
            if (!_loop) return;
            Dispatcher.BeginInvoke(() =>
            {
                _player.Stop();
                _player.Play();
            });
        };
    }

    private async void ShowText()
    {
        TextView.Visibility = Visibility.Visible;
        try { TextView.Text = await _client.TextAsync(Current.Path); }
        catch { TextView.Text = File.Exists(Current.Path) ? File.ReadAllText(Current.Path) : Current.Path; }
    }

    private void DrawWaveform(string path)
    {
        WaveCanvas.Children.Clear();
        try
        {
            using var reader = new AudioFileReader(path);
            var samples = new float[reader.WaveFormat.SampleRate * reader.WaveFormat.Channels];
            var peaks = new List<float>();
            int read;
            while ((read = reader.Read(samples, 0, samples.Length)) > 0)
            {
                float peak = 0;
                for (var i = 0; i < read; i++) peak = Math.Max(peak, Math.Abs(samples[i]));
                peaks.Add(peak);
            }
            var width = Math.Max(400, WaveCanvas.ActualWidth);
            var step = Math.Max(1, peaks.Count / (int)width);
            for (var x = 0; x < width; x++)
            {
                var peak = peaks.Count == 0 ? 0 : peaks[Math.Min(peaks.Count - 1, x * step)];
                var h = Math.Max(2, peak * 120);
                var line = new System.Windows.Shapes.Line
                {
                    X1 = x, X2 = x, Y1 = 70 - h / 2, Y2 = 70 + h / 2,
                    Stroke = new SolidColorBrush(Color.FromRgb(124, 196, 255)),
                    StrokeThickness = 1,
                };
                WaveCanvas.Children.Add(line);
            }
        }
        catch
        {
            // Non-wav mock outputs still play through LibVLC.
        }
    }

    private void PrevClick(object sender, RoutedEventArgs e) { if (_index > 0) { _index--; ShowCurrent(); } }
    private void NextClick(object sender, RoutedEventArgs e) { if (_index < _items.Count - 1) { _index++; ShowCurrent(); } }
    private void FitClick(object sender, RoutedEventArgs e) { ImageView.Stretch = Stretch.Uniform; ImageScale.ScaleX = ImageScale.ScaleY = 1; }
    private void ActualClick(object sender, RoutedEventArgs e) { ImageView.Stretch = Stretch.None; ImageScale.ScaleX = ImageScale.ScaleY = 1; }
    private void LoopClick(object sender, RoutedEventArgs e) => _loop = !_loop;
    private void PlayClick(object sender, RoutedEventArgs e) => _player?.Play();
    private void PauseClick(object sender, RoutedEventArgs e) => _player?.Pause();

    private void OpenClick(object sender, RoutedEventArgs e)
    {
        Process.Start(new ProcessStartInfo { FileName = Current.Path, UseShellExecute = true });
    }

    private void FolderClick(object sender, RoutedEventArgs e)
    {
        Process.Start(new ProcessStartInfo { FileName = "explorer.exe", Arguments = $"/select,\"{Current.Path}\"", UseShellExecute = true });
    }

    private void CopyClick(object sender, RoutedEventArgs e) => Clipboard.SetText(Current.Path);

    private void ReuseClick(object sender, RoutedEventArgs e)
    {
        Reused = Current;
        DialogResult = true;
    }

    private async void DeleteClick(object sender, RoutedEventArgs e)
    {
        if (MessageBox.Show("Delete this output?", "Lumen Studio", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
        await _client.PostAsync("/api/assets/delete", new { id = Current.Id });
        Close();
    }

    private void ImageWheel(object sender, MouseWheelEventArgs e)
    {
        var next = Math.Clamp(ImageScale.ScaleX + (e.Delta > 0 ? 0.1 : -0.1), 0.2, 8);
        ImageScale.ScaleX = ImageScale.ScaleY = next;
    }

    private void PanStart(object sender, MouseButtonEventArgs e) { _panning = true; _panOrigin = e.GetPosition(ImageScroll); ImageScroll.CaptureMouse(); }
    private void PanMove(object sender, MouseEventArgs e)
    {
        if (!_panning) return;
        var now = e.GetPosition(ImageScroll);
        ImageScroll.ScrollToHorizontalOffset(ImageScroll.HorizontalOffset - (now.X - _panOrigin.X));
        ImageScroll.ScrollToVerticalOffset(ImageScroll.VerticalOffset - (now.Y - _panOrigin.Y));
        _panOrigin = now;
    }
    private void PanEnd(object sender, MouseButtonEventArgs e) { _panning = false; ImageScroll.ReleaseMouseCapture(); }

    private void SeekChanged(object sender, RoutedPropertyChangedEventArgs<double> e)
    {
        if (_player != null && _player.Length > 0) _player.Time = (long)(e.NewValue * _player.Length);
    }

    private void VolumeChanged(object sender, RoutedPropertyChangedEventArgs<double> e)
    {
        if (_player != null) _player.Volume = (int)e.NewValue;
    }

    private void WaveSeek(object sender, MouseButtonEventArgs e)
    {
        if (_player == null || _player.Length <= 0) return;
        var x = e.GetPosition(WaveCanvas).X / Math.Max(1, WaveCanvas.ActualWidth);
        _player.Time = (long)(x * _player.Length);
    }

    private void OnKeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Escape) Close();
        if (e.Key == Key.Left) PrevClick(sender, e);
        if (e.Key == Key.Right) NextClick(sender, e);
        if (e.Key == Key.Space && _player != null)
        {
            if (_player.IsPlaying) _player.Pause(); else _player.Play();
        }
    }

    private void DisposePlayer()
    {
        _player?.Stop();
        _player?.Dispose();
        _lib?.Dispose();
        _player = null;
        _lib = null;
    }
}
