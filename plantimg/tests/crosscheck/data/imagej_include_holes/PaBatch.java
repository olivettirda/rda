import ij.*;
import ij.process.*;
import ij.measure.*;
import ij.plugin.filter.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;

/** manifest.tsv 의 각 줄(name, file, includeHoles, excludeEdges, min, max)마다 ImageJ 1.54p Analyze Particles 를 돌려
 *  남은 입자의 XStart, YStart, Area 를 out.tsv 에 적습니다. 입력은 P5 PGM(0/255). */
public class PaBatch {
    static ByteProcessor readPgm(Path p) throws IOException {
        byte[] all = Files.readAllBytes(p);
        int pos = 0; String[] tok = new String[4]; int t = 0;
        while (t < 4) {
            while (Character.isWhitespace(all[pos])) pos++;
            int s = pos; while (!Character.isWhitespace(all[pos])) pos++;
            tok[t++] = new String(all, s, pos - s);
        }
        pos++;
        int w = Integer.parseInt(tok[1]), h = Integer.parseInt(tok[2]);
        byte[] px = Arrays.copyOfRange(all, pos, pos + w * h);
        return new ByteProcessor(w, h, px);
    }
    public static void main(String[] args) throws Exception {
        Prefs.blackBackground = true;
        Path dir = Paths.get(args[0]);
        List<String> lines = Files.readAllLines(dir.resolve("manifest.tsv"));
        try (PrintWriter out = new PrintWriter(Files.newBufferedWriter(dir.resolve("out_ij.tsv")))) {
            for (String line : lines) {
                if (line.isBlank()) continue;
                String[] f = line.split("\t");
                ByteProcessor ip = readPgm(dir.resolve(f[1]));
                int opts = ParticleAnalyzer.SHOW_NONE | ParticleAnalyzer.RECORD_STARTS;
                if (f[2].equals("1")) opts |= ParticleAnalyzer.INCLUDE_HOLES;
                if (f[3].equals("1")) opts |= ParticleAnalyzer.EXCLUDE_EDGE_PARTICLES;
                double min = Double.parseDouble(f[4]);
                double max = f[5].equals("inf") ? Double.POSITIVE_INFINITY : Double.parseDouble(f[5]);
                ImagePlus imp = new ImagePlus(f[0], ip);
                ip.setThreshold(255, 255, ImageProcessor.NO_LUT_UPDATE);
                ResultsTable rt = new ResultsTable();
                ParticleAnalyzer pa = new ParticleAnalyzer(opts, Measurements.AREA, rt, min, max);
                pa.setHideOutputImage(true);
                pa.analyze(imp);
                StringBuilder sb = new StringBuilder(f[0]);
                for (int i = 0; i < rt.size(); i++)
                    sb.append(String.format("\t%d,%d,%.0f", (int) rt.getValue("XStart", i), (int) rt.getValue("YStart", i), rt.getValue("Area", i)));
                out.println(sb);
            }
        }
    }
}
