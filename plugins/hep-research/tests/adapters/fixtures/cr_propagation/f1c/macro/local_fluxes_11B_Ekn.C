#ifdef __CLING__
#pragma cling optimize(0)
#endif
void local_fluxes_11B_Ekn()
{
//=========Macro generated from canvas: local_fluxes_11B_Ekn/11B (local fluxes)
//=========  (Mon Nov 23 00:07:35 2026) by ROOT version 6.40.02
   TCanvas *local_fluxes_11B_Ekn = new TCanvas("local_fluxes_11B_Ekn", "11B (local fluxes)", 0, 0, 500, 350);
   gStyle->SetOptFit(0);
   gStyle->SetOptStat(0);
   gStyle->SetOptTitle(1);
   local_fluxes_11B_Ekn->SetHighLightColor(2);
   TColor::SetPalette(1, nullptr);
   local_fluxes_11B_Ekn->Range(-2.23882,-11.7595,3.536699,3.34939);
   local_fluxes_11B_Ekn->SetFillColor(0);
   local_fluxes_11B_Ekn->SetFillStyle(1001);
   local_fluxes_11B_Ekn->SetBorderMode(0);
   local_fluxes_11B_Ekn->SetBorderSize(0);
   local_fluxes_11B_Ekn->SetLogx();
   local_fluxes_11B_Ekn->SetLogy();
   local_fluxes_11B_Ekn->SetLogz();
   local_fluxes_11B_Ekn->SetTickx(1);
   local_fluxes_11B_Ekn->SetTicky(1);
   local_fluxes_11B_Ekn->SetLeftMargin(0.12);
   local_fluxes_11B_Ekn->SetRightMargin(0.02);
   local_fluxes_11B_Ekn->SetTopMargin(0.05);
   local_fluxes_11B_Ekn->SetBottomMargin(0.13);
   local_fluxes_11B_Ekn->SetFrameFillStyle(0);
   local_fluxes_11B_Ekn->SetFrameLineStyle(0);
   local_fluxes_11B_Ekn->SetFrameLineColor(0);
   local_fluxes_11B_Ekn->SetFrameBorderSize(0);
   local_fluxes_11B_Ekn->SetFrameFillStyle(0);
   local_fluxes_11B_Ekn->SetFrameLineStyle(0);
   local_fluxes_11B_Ekn->SetFrameLineColor(0);
   local_fluxes_11B_Ekn->SetFrameBorderSize(0);
   
   TMultiGraph *multigraph = new TMultiGraph();
   multigraph->SetName("mg_local_fluxes_11B_Ekn");
   multigraph->SetTitle(";Ekn [GeV/n];^{11}B  [GeV/n m^{2} s sr]^{-1}");
   
   std::vector<Double_t> graph_x_vect8{
      0.031622776602, 0.03548133892370733, 0.03981071705573658, 0.04466835921552407, 0.05011872336320011, 0.05623413251955757, 0.06309573444859685, 0.07079457843905181, 0.07943282347313282, 0.08912509381415264,
      0.1000000000008589, 0.1122018454311443, 0.1258925411804626, 0.141253754463429, 0.1584893192473833, 0.1778279410052944, 0.199526231498433, 0.2238721138585359, 0.2511886431528322, 0.2818382931285086,
      0.3162277660191083, 0.3548133892360728, 0.3981071705562432, 0.4466835921539811, 0.5011872336305879, 0.5623413251939899, 0.6309573444841895, 0.7079457843885218, 0.7943282347290885, 0.8912509381390133,
      1.00000000000577, 1.122018454308279, 1.258925411801076, 1.412537544630307, 1.584893192469364, 1.778279410047929, 1.995262314978704, 2.238721138579047, 2.51188643152124, 2.818382931277139,
      3.162277660182166, 3.548133892350723, 3.981071705551206, 4.466835921527216, 5.011872336291747, 5.623413251924044, 6.309573444824103, 7.079457843865257, 7.943282347268487, 8.912509381365004,
      10.0000000000295, 11.22018454305115, 12.58925411797526, 14.12537544626324, 15.84893192464895, 17.78279410042915, 19.95262314973078, 22.38721138572734, 25.11886431514157, 28.18382931269192,
      31.62277660173249, 35.48133892340719, 39.81071705539981, 44.66835921514621, 50.11872336277614, 56.23413251908188, 63.09573444806312, 70.79457843845294, 79.4328234724609, 89.12509381339872,
      100.000000000013, 112.2018454301951, 125.8925411793976, 141.2537544622341, 158.4893192460426, 177.8279410037901, 199.5262314967451, 223.8721138566422, 251.1886431507074, 281.8382931261244,
      316.2277660164332, 354.8133892330713, 398.1071705528755, 446.6835921502026, 501.1872336263482, 562.341325189233, 630.9573444788521, 707.9457843825332, 794.3282347223691, 891.2509381314741,
      999.9999999973104, 1122.018454298788, 1258.925411790426, 1412.537544618358, 1584.893192455957, 1778.279410032887, 1995.262314961825, 2238.721138560109, 2511.8864315
   };
   std::vector<Double_t> graph_y_vect9{
      83.84593114387683, 89.69208831560908, 95.13696096659388, 100.7952984501033, 105.7257869281002, 110.696748114986, 114.5334632908259, 118.2280747731575, 120.3380302197277, 122.1733691763878,
      121.9983760196375, 121.5378512621526, 118.7644743415, 115.8603109426251, 110.5777521212547, 105.4486632794558, 98.21224268664487, 91.41187978397869, 83.1334422028241, 75.43713294603306,
      67.09931452724356, 59.36285770235957, 51.71991810737618, 44.69269868222191, 38.17443589983919, 32.3083254150004, 27.08166697934099, 22.50005740827566, 18.53335265412057, 15.14076563771607,
      12.27126367004803, 9.869367942560954, 7.878478909094429, 6.24353052975912, 4.91275701370562, 3.838784776044786, 2.979195450937691, 2.29669949267804, 1.759035851722649, 1.338689671405245,
      1.012498499562353, 0.7611995349119878, 0.5689560294760738, 0.4228897291107573, 0.3126375702191652, 0.2299442072167513, 0.1682968748247003, 0.1226052605336234, 0.0889262371843776, 0.06423130628224513,
      0.04621328636992281, 0.03312802149799406, 0.02366656564591535, 0.01685331093820524, 0.01196577203366355, 0.008472130899393119, 0.005983115715052507, 0.004215281616800772, 0.002963241602668169, 0.002078838907641171,
      0.001455644162200868, 0.001017496509124614, 0.0007100880782762588, 0.0004948198693511864, 0.000344340139892314, 0.0002393205413027524, 0.0001661371367969926, 0.0001152091998305197, 7.9813701302095e-05, 5.524218666429035e-05,
      3.820304473739386e-05, 2.639896575884697e-05, 1.82290274912469e-05, 1.257915506591539e-05, 8.675062807082584e-06, 5.979253983497437e-06, 4.119011440541016e-06, 2.836139149653989e-06, 1.951938655569357e-06, 1.342836671236613e-06,
      9.234465878124927e-07, 6.348104178161325e-07, 4.36245685970264e-07, 2.996976683292574e-07, 2.058307154484439e-07, 1.413254417181282e-07, 9.701121491861746e-08, 6.657672369765824e-08, 4.56802712781762e-08, 3.133625455336837e-08,
      2.14923328849809e-08, 1.473816986356333e-08, 1.010490303306524e-08, 6.927141121857269e-09, 4.748031292522606e-09, 3.253979486390595e-09, 2.22977741147682e-09, 1.527767166808185e-09, 1.046663107398078e-09
   };
   TGraph *graph = new TGraph(99, graph_x_vect8.data(), graph_y_vect9.data());
   graph->SetName("model_11B_Ekn_Model2DKisoVc_SolMod0DFF_phi0_00GV_");
   graph->SetTitle("");
   graph->SetLineWidth(2);
   
   TH1F *Graph_histogram5 = new TH1F("Graph_histogram5", "", 100, 0.0284604989418, 2763.07191237234);
   Graph_histogram5->SetMinimum(9.419967966582702e-10);
   Graph_histogram5->SetMaximum(134.3907060939219);
   Graph_histogram5->SetDirectory(nullptr);
   Graph_histogram5->SetStats(0);
   Graph_histogram5->SetFillColor(0);
   Graph_histogram5->SetFillStyle(0);
   Graph_histogram5->SetLineWidth(2);
   Graph_histogram5->GetXaxis()->SetTitle("Ekn [GeV/n]");
   Graph_histogram5->GetXaxis()->CenterTitle(true);
   Graph_histogram5->GetXaxis()->SetNdivisions(512);
   Graph_histogram5->GetXaxis()->SetLabelFont(132);
   Graph_histogram5->GetXaxis()->SetLabelOffset(0.002000000094994903);
   Graph_histogram5->GetXaxis()->SetLabelSize(0.05499999970197678);
   Graph_histogram5->GetXaxis()->SetTitleSize(0.05499999970197678);
   Graph_histogram5->GetXaxis()->SetTitleOffset(1.100000023841858);
   Graph_histogram5->GetXaxis()->SetTitleFont(132);
   Graph_histogram5->GetYaxis()->SetTitle("^{11}B  [GeV/n m^{2} s sr]^{-1}");
   Graph_histogram5->GetYaxis()->CenterTitle(true);
   Graph_histogram5->GetYaxis()->SetNdivisions(512);
   Graph_histogram5->GetYaxis()->SetLabelFont(132);
   Graph_histogram5->GetYaxis()->SetLabelOffset(0.002000000094994903);
   Graph_histogram5->GetYaxis()->SetLabelSize(0.05499999970197678);
   Graph_histogram5->GetYaxis()->SetTitleSize(0.05499999970197678);
   Graph_histogram5->GetYaxis()->SetTickLength(0.01999999955296516);
   Graph_histogram5->GetYaxis()->SetTitleOffset(1);
   Graph_histogram5->GetYaxis()->SetTitleFont(132);
   Graph_histogram5->GetZaxis()->SetLabelFont(132);
   Graph_histogram5->GetZaxis()->SetLabelOffset(0.01499999966472387);
   Graph_histogram5->GetZaxis()->SetLabelSize(0.05499999970197678);
   Graph_histogram5->GetZaxis()->SetTitleSize(0.05499999970197678);
   Graph_histogram5->GetZaxis()->SetTitleOffset(1);
   Graph_histogram5->GetZaxis()->SetTitleFont(132);
   graph->SetHistogram(Graph_histogram5);
   
   multigraph->Add(graph,"L");
   
   TH1F *MGraph_histogram5 = new TH1F("MGraph_histogram5", "", 100, 0.0284604989418, 2637.47917193617);
   MGraph_histogram5->SetMinimum(1.601973704646543e-10);
   MGraph_histogram5->SetMaximum(392.5960494649672);
   MGraph_histogram5->SetDirectory(nullptr);
   MGraph_histogram5->SetStats(0);
   MGraph_histogram5->SetFillColor(0);
   MGraph_histogram5->SetFillStyle(0);
   MGraph_histogram5->SetLineWidth(2);
   MGraph_histogram5->GetXaxis()->SetTitle("Ekn [GeV/n]");
   MGraph_histogram5->GetXaxis()->CenterTitle(true);
   MGraph_histogram5->GetXaxis()->SetNdivisions(512);
   MGraph_histogram5->GetXaxis()->SetLabelFont(132);
   MGraph_histogram5->GetXaxis()->SetLabelOffset(0.002000000094994903);
   MGraph_histogram5->GetXaxis()->SetLabelSize(0.05499999970197678);
   MGraph_histogram5->GetXaxis()->SetTitleSize(0.05499999970197678);
   MGraph_histogram5->GetXaxis()->SetTitleOffset(1.100000023841858);
   MGraph_histogram5->GetXaxis()->SetTitleFont(132);
   MGraph_histogram5->GetYaxis()->SetTitle("^{11}B  [GeV/n m^{2} s sr]^{-1}");
   MGraph_histogram5->GetYaxis()->CenterTitle(true);
   MGraph_histogram5->GetYaxis()->SetNdivisions(512);
   MGraph_histogram5->GetYaxis()->SetLabelFont(132);
   MGraph_histogram5->GetYaxis()->SetLabelOffset(0.002000000094994903);
   MGraph_histogram5->GetYaxis()->SetLabelSize(0.05499999970197678);
   MGraph_histogram5->GetYaxis()->SetTitleSize(0.05499999970197678);
   MGraph_histogram5->GetYaxis()->SetTickLength(0.01999999955296516);
   MGraph_histogram5->GetYaxis()->SetTitleOffset(1);
   MGraph_histogram5->GetYaxis()->SetTitleFont(132);
   MGraph_histogram5->GetZaxis()->SetLabelFont(132);
   MGraph_histogram5->GetZaxis()->SetLabelOffset(0.01499999966472387);
   MGraph_histogram5->GetZaxis()->SetLabelSize(0.05499999970197678);
   MGraph_histogram5->GetZaxis()->SetTitleSize(0.05499999970197678);
   MGraph_histogram5->GetZaxis()->SetTitleOffset(1);
   MGraph_histogram5->GetZaxis()->SetTitleFont(132);
   MGraph_histogram5->GetXaxis()->SetLimits(0.0284605, 2637.479);
   multigraph->SetHistogram(MGraph_histogram5);
   
   multigraph->Draw("A");
   TText *text = new TText(0.12, 0.965, "USINE V3.5 (https://lpsc.in2p3.fr/usine)");
   text->SetTextFont(92);
   text->SetTextSize(0.035);
   text->SetNDC();
   text->Draw();
   
   TLegend *leg = new TLegend(0.5, 0.5, 0.95, 0.93, nullptr, "brNDC");
   leg->SetBorderSize(0);
   leg->SetTextFont(132);
   leg->SetLineColor(1);
   leg->SetLineStyle(1);
   leg->SetLineWidth(1);
   leg->SetFillColor(0);
   leg->SetFillStyle(1001);
   leg->Draw();
   
   leg = new TLegend(0.16, 0.7, 0.87, 0.93, nullptr, "brNDC");
   leg->SetBorderSize(0);
   leg->SetTextFont(132);
   leg->SetTextSize(0.04);
   leg->SetLineColor(1);
   leg->SetLineStyle(1);
   leg->SetLineWidth(1);
   leg->SetFillColor(0);
   leg->SetFillStyle(1001);
   TLegendEntry *legentry = leg->AddEntry("NULL","#sigma_{data}: kErrTot","h");
   legentry->SetTextFont(132);
   legentry = leg->AddEntry("NULL","Model2DKisoVc","");
   legentry->SetTextFont(132);
   legentry = leg->AddEntry("model_11B_Ekn_Model2DKisoVc_SolMod0DFF_phi0_00GV_","IS","L");
   legentry->SetLineWidth(2);
   legentry->SetTextColor(1);
   legentry->SetTextFont(132);
   leg->Draw();
   local_fluxes_11B_Ekn->Modified();
   local_fluxes_11B_Ekn->SetSelected(local_fluxes_11B_Ekn);
}
