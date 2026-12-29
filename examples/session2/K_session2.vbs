Language="VBSCRIPT"
' catre second native session, schema catre.session2/1, host wsh.
' Written by tools/session2.py. Read docs/SESSION-2.md before you run it.
'
' Run it in an empty CATIA V5 session with the unpacked archive as its folder.
'   1. It builds 28 small parts natively and saves each in five states.
'   2. For 32 pairs it changes one dimension of a part, and opens the same
'      part as an offline editor changed it.
'   3. It opens 9 copies of one plate whose data disagree on purpose.
' Then it asks you to restart CATIA and to run it again. The second run opens
' what the first run saved, measures and closes it.
' A part that fails does not end the run. Every step is written to
' session2_report.txt before it starts. If CATIA crashes, start it again and
' run the macro again: it skips the part that crashed.
' It writes only into that folder. It changes no setting, deletes nothing and
' overwrites nothing. The saved parts contain the folder path. Use a neutral
' folder.

Dim Fso, ReportPath, Folder, Stage, Reason, Finished, VolumeSource, Current, Blocked, Session
Dim Direction, CurrentId, Pad, Pocket, Hole, Extra, Tool, ToolPad, Param, Feature, Patcher, Found

Dim CATIA
Set CATIA = GetObject(, "CATIA.Application")

Function Ask()
    Ask = ""
    If WScript.Arguments.Count >= 1 Then Ask = WScript.Arguments(0)
End Function

Sub Tell(text)
    WScript.Echo text
End Sub

Sub CATMain()
    Stage = "start"
    Reason = ""
    Finished = False
    Blocked = False
    VolumeSource = ""
    Direction = -1
    Patcher = ""
    Found = ""
    Set Current = Nothing
    Set Fso = CreateObject("Scripting.FileSystemObject")
    Folder = Ask()
    If Folder = "" Then
        Tell "No folder given. Nothing was done."
        Exit Sub
    End If
    If Not Fso.FolderExists(Folder) Then
        Tell "The folder does not exist. Nothing was done."
        Exit Sub
    End If
    If Fso.GetFolder(Folder).SubFolders.Count <> 0 Or Strangers() <> 0 Then
        Tell "The folder must hold the unpacked archive and nothing else. Nothing was done."
        Exit Sub
    End If
    If CATIA.Documents.Count <> 0 Then
        Tell "Close all CATIA documents first, also the empty product that CATIA opens at start. " & "Nothing was done."
        Exit Sub
    End If
    ReportPath = Fso.BuildPath(Folder, "session2_report.txt")
    If Done("result=complete") Then
        Tell "This folder holds a complete session. Nothing was done."
        Exit Sub
    End If
    If Not Fso.FileExists(ReportPath) Then
        Note "schema", "catre.session2/1"
        Note "host", "wsh"
    End If
    Session = Sessions() + 1
    Note "s" & Session & ".session", "begin"
    Note "s" & Session & ".catia.version", Num(CATIA.SystemConfiguration.Version)
    Note "s" & Session & ".catia.release", Num(CATIA.SystemConfiguration.Release)
    Note "s" & Session & ".catia.service_pack", Num(CATIA.SystemConfiguration.ServicePack)
    If Not Done("first=complete") Then
        Note "s" & Session & ".run", "first"
        FirstRun
    Else
        Note "s" & Session & ".run", "second"
        SecondRun
    End If
End Sub

' Stages 1 to 3.
Sub FirstRun()
    Probe
    Run "h_pad_len", "harvest", "", 0
    Run "h_pad_second", "harvest", "", 0
    Run "h_pad_sym", "harvest", "", 0
    Run "h_twin_pad", "harvest", "", 0
    Run "h_pocket_depth", "harvest", "", 0
    Run "h_pocket_through", "harvest", "", 0
    Run "h_circle_radius", "harvest", "", 0
    Run "h_plate_big", "harvest", "", 0
    Run "h_hole_blind", "harvest", "", 0
    Run "h_hole_depth", "harvest", "", 0
    Run "h_hole_v", "harvest", "", 0
    Run "h_hole_through", "harvest", "", 0
    Run "h_hole_cbore", "harvest", "", 0
    Run "h_hole_csink", "harvest", "", 0
    Run "h_hole_cdrill", "harvest", "", 0
    Run "h_hole_taper", "harvest", "", 0
    Run "h_hole_thread", "harvest", "", 0
    Run "h_hole_moved", "harvest", "", 0
    Run "h_shaft", "harvest", "", 0
    Run "h_pattern_rect", "harvest", "", 0
    Run "h_mirror", "harvest", "", 0
    Run "h_boolean_add", "harvest", "", 0
    Run "h_boolean_remove", "harvest", "", 0
    Run "h_fillet", "harvest", "", 0
    Run "h_chamfer", "harvest", "", 0
    Run "h_shell", "harvest", "", 0
    Run "h_sketch_cst", "harvest", "", 0
    Run "h_formula", "harvest", "", 0
    Run "n_e01", "native", "E01_original.CATPart", 63418
    Run "o_e01", "offline", "E01_edited.CATPart", 63418
    Run "n_e02", "native", "E02_original.CATPart", 63418
    Run "o_e02", "offline", "E02_edited.CATPart", 63418
    Run "n_e03", "native", "E03_original.CATPart", 66727
    Run "o_e03", "offline", "E03_edited.CATPart", 66727
    Run "n_e04", "native", "E04_original.CATPart", 66727
    Run "o_e04", "offline", "E04_edited.CATPart", 66727
    Run "n_e05", "native", "E05_original.CATPart", 64602
    Run "o_e05", "offline", "E05_edited.CATPart", 64602
    Run "n_e06", "native", "E06_original.CATPart", 64602
    Run "o_e06", "offline", "E06_edited.CATPart", 64602
    Run "n_e07", "native", "E07_original.CATPart", 64094
    Run "o_e07", "offline", "E07_edited.CATPart", 64094
    Run "n_e08", "native", "E08_original.CATPart", 64094
    Run "o_e08", "offline", "E08_edited.CATPart", 64094
    Run "n_e09", "native", "E09_original.CATPart", 69605
    Run "o_e09", "offline", "E09_edited.CATPart", 69608
    Run "n_e10", "native", "E10_original.CATPart", 69605
    Run "o_e10", "offline", "E10_edited.CATPart", 69605
    Run "n_e11", "native", "E11_original.CATPart", 69605
    Run "o_e11", "offline", "E11_edited.CATPart", 69605
    Run "n_e12", "native", "E12_original.CATPart", 69605
    Run "o_e12", "offline", "E12_edited.CATPart", 69605
    Run "n_e13", "native", "E13_original.CATPart", 66240
    Run "o_e13", "offline", "E13_edited.CATPart", 66240
    Run "n_e14", "native", "E14_original.CATPart", 66240
    Run "o_e14", "offline", "E14_edited.CATPart", 66240
    Run "n_e15", "native", "E15_original.CATPart", 77612
    Run "o_e15", "offline", "E15_edited.CATPart", 77612
    Run "n_e16", "native", "E16_original.CATPart", 77612
    Run "o_e16", "offline", "E16_edited.CATPart", 77618
    Run "n_e17", "native", "E17_original.CATPart", 77612
    Run "o_e17", "offline", "E17_edited.CATPart", 77612
    Run "n_e18", "native", "E18_original.CATPart", 77612
    Run "o_e18", "offline", "E18_edited.CATPart", 77618
    Run "n_e19", "native", "E19_original.CATPart", 75646
    Run "o_e19", "offline", "E19_edited.CATPart", 75646
    Run "n_e20", "native", "E20_original.CATPart", 75646
    Run "o_e20", "offline", "E20_edited.CATPart", 75652
    Run "n_e21", "native", "E21_original.CATPart", 75646
    Run "o_e21", "offline", "E21_edited.CATPart", 75646
    Run "n_e22", "native", "E22_original.CATPart", 75646
    Run "o_e22", "offline", "E22_edited.CATPart", 75655
    Run "n_e23", "native", "E23_original.CATPart", 76607
    Run "o_e23", "offline", "E23_edited.CATPart", 76607
    Run "n_e24", "native", "E24_original.CATPart", 76607
    Run "o_e24", "offline", "E24_edited.CATPart", 76613
    Run "n_e25", "native", "E25_original.CATPart", 76607
    Run "o_e25", "offline", "E25_edited.CATPart", 76607
    Run "n_e26", "native", "E26_original.CATPart", 76607
    Run "o_e26", "offline", "E26_edited.CATPart", 76616
    Run "n_e27", "native", "E27_original.CATPart", 76607
    Run "o_e27", "offline", "E27_edited.CATPart", 76610
    Run "n_e28", "native", "E28_original.CATPart", 76607
    Run "o_e28", "offline", "E28_edited.CATPart", 76610
    Run "n_e29", "native", "E29_original.CATPart", 65327
    Run "o_e29", "offline", "E29_edited.CATPart", 65327
    Run "n_e30", "native", "E30_original.CATPart", 85688
    Run "o_e30", "offline", "E30_edited.CATPart", 85688
    Run "n_e31", "native", "E31_original.CATPart", 122661
    Run "o_e31", "offline", "E31_edited.CATPart", 122696
    Run "n_e32", "native", "E32_original.CATPart", 78133
    Run "o_e32", "offline", "E32_edited.CATPart", 78130
    Run "g_1", "sweep", "G1_plate.CATPart", 63418
    Run "g_2", "sweep", "G2_plate.CATPart", 63418
    Run "g_3", "sweep", "G3_plate.CATPart", 63418
    Run "g_4", "sweep", "G4_plate.CATPart", 63418
    Run "g_5", "sweep", "G5_plate.CATPart", 63418
    Run "g_6", "sweep", "G6_plate.CATPart", 63418
    Run "g_7", "sweep", "G7_plate.CATPart", 63418
    Run "g_8", "sweep", "G8_plate.CATPart", 63418
    Run "p_identity", "patch", "", 0
    Run "p_pad", "patch", "", 0
    Run "p_pocket", "patch", "", 0
    Run "p_radius1", "patch", "", 0
    Run "p_radius2", "patch", "", 0
    Run "p_hole", "patch", "", 0
    Run "m_e01", "mixed", "M01_mixed.CATPart", 63418
    Run "m_e02", "mixed", "M02_mixed.CATPart", 63418
    Run "m_e03", "mixed", "M03_mixed.CATPart", 66727
    Run "m_e04", "mixed", "M04_mixed.CATPart", 66727
    Run "m_e05", "mixed", "M05_mixed.CATPart", 64602
    Run "m_e06", "mixed", "M06_mixed.CATPart", 64602
    Run "m_e07", "mixed", "M07_mixed.CATPart", 64094
    Run "m_e08", "mixed", "M08_mixed.CATPart", 64094
    Run "m_e09", "mixed", "M09_mixed.CATPart", 69605
    Run "m_e10", "mixed", "M10_mixed.CATPart", 69605
    Run "m_e11", "mixed", "M11_mixed.CATPart", 69605
    Run "m_e12", "mixed", "M12_mixed.CATPart", 69605
    Run "m_e13", "mixed", "M13_mixed.CATPart", 66240
    Run "m_e15", "mixed", "M15_mixed.CATPart", 77612
    Run "m_e16", "mixed", "M16_mixed.CATPart", 77612
    Run "m_e17", "mixed", "M17_mixed.CATPart", 77612
    Run "m_e18", "mixed", "M18_mixed.CATPart", 77612
    Run "m_e19", "mixed", "M19_mixed.CATPart", 75646
    Run "m_e20", "mixed", "M20_mixed.CATPart", 75646
    Run "m_e21", "mixed", "M21_mixed.CATPart", 75646
    Run "m_e22", "mixed", "M22_mixed.CATPart", 75646
    Run "m_e23", "mixed", "M23_mixed.CATPart", 76607
    Run "m_e24", "mixed", "M24_mixed.CATPart", 76607
    Run "m_e25", "mixed", "M25_mixed.CATPart", 76607
    Run "m_e26", "mixed", "M26_mixed.CATPart", 76607
    Run "m_e27", "mixed", "M27_mixed.CATPart", 76607
    Run "m_e28", "mixed", "M28_mixed.CATPart", 76607
    Run "m_e29", "mixed", "M29_mixed.CATPart", 65327
    Run "m_e30", "mixed", "M30_mixed.CATPart", 85688
    Run "m_e31", "mixed", "M31_mixed.CATPart", 122661
    Run "m_e32", "mixed", "M32_mixed.CATPart", 78133
    Run "a_control", "ablate", "K5_13.CATPart", 63418
    Run "a_display", "ablate", "A1_display.CATPart", 63418
    Run "a_behind", "ablate", "A2_solid_behind.CATPart", 63418
    Run "a_ahead", "ablate", "A3_solid_ahead.CATPart", 63418
    Run "a_pocket_off", "ablate", "A4_pocket_off.CATPart", 63418
    Run "a_all_off", "ablate", "A5_all_off.CATPart", 63418
    Run "a_pending", "ablate", "A6_pending.CATPart", 63418
    Run "a_number", "ablate", "A7_number_only.CATPart", 63418
    Run "a_empty", "ablate", "A8_no_solid.CATPart", 55330
    Note "s" & Session & ".volume_source", VolumeSource
    If Blocked Then
        Note "s" & Session & ".result", "blocked"
        Tell "A part could not be closed. Close it without saving, then run the macro again."
    Else
        Note "first", "complete"
        Tell "First run done. Close CATIA, start it again with no document open, " & "and run this macro again with the same folder."
    End If
End Sub

' Stage 4, in a session that was started after the first run.
Sub SecondRun()
    Run "f_n_e01", "fresh", "s2_n_e01__final.CATPart", 0
    Run "f_o_e01", "fresh", "s2_o_e01__final.CATPart", 0
    Run "f_n_e02", "fresh", "s2_n_e02__final.CATPart", 0
    Run "f_o_e02", "fresh", "s2_o_e02__final.CATPart", 0
    Run "f_n_e03", "fresh", "s2_n_e03__final.CATPart", 0
    Run "f_o_e03", "fresh", "s2_o_e03__final.CATPart", 0
    Run "f_n_e04", "fresh", "s2_n_e04__final.CATPart", 0
    Run "f_o_e04", "fresh", "s2_o_e04__final.CATPart", 0
    Run "f_n_e05", "fresh", "s2_n_e05__final.CATPart", 0
    Run "f_o_e05", "fresh", "s2_o_e05__final.CATPart", 0
    Run "f_n_e06", "fresh", "s2_n_e06__final.CATPart", 0
    Run "f_o_e06", "fresh", "s2_o_e06__final.CATPart", 0
    Run "f_n_e07", "fresh", "s2_n_e07__final.CATPart", 0
    Run "f_o_e07", "fresh", "s2_o_e07__final.CATPart", 0
    Run "f_n_e08", "fresh", "s2_n_e08__final.CATPart", 0
    Run "f_o_e08", "fresh", "s2_o_e08__final.CATPart", 0
    Run "f_n_e09", "fresh", "s2_n_e09__final.CATPart", 0
    Run "f_o_e09", "fresh", "s2_o_e09__final.CATPart", 0
    Run "f_n_e10", "fresh", "s2_n_e10__final.CATPart", 0
    Run "f_o_e10", "fresh", "s2_o_e10__final.CATPart", 0
    Run "f_n_e11", "fresh", "s2_n_e11__final.CATPart", 0
    Run "f_o_e11", "fresh", "s2_o_e11__final.CATPart", 0
    Run "f_n_e12", "fresh", "s2_n_e12__final.CATPart", 0
    Run "f_o_e12", "fresh", "s2_o_e12__final.CATPart", 0
    Run "f_n_e13", "fresh", "s2_n_e13__final.CATPart", 0
    Run "f_o_e13", "fresh", "s2_o_e13__final.CATPart", 0
    Run "f_n_e14", "fresh", "s2_n_e14__final.CATPart", 0
    Run "f_o_e14", "fresh", "s2_o_e14__final.CATPart", 0
    Run "f_n_e15", "fresh", "s2_n_e15__final.CATPart", 0
    Run "f_o_e15", "fresh", "s2_o_e15__final.CATPart", 0
    Run "f_n_e16", "fresh", "s2_n_e16__final.CATPart", 0
    Run "f_o_e16", "fresh", "s2_o_e16__final.CATPart", 0
    Run "f_n_e17", "fresh", "s2_n_e17__final.CATPart", 0
    Run "f_o_e17", "fresh", "s2_o_e17__final.CATPart", 0
    Run "f_n_e18", "fresh", "s2_n_e18__final.CATPart", 0
    Run "f_o_e18", "fresh", "s2_o_e18__final.CATPart", 0
    Run "f_n_e19", "fresh", "s2_n_e19__final.CATPart", 0
    Run "f_o_e19", "fresh", "s2_o_e19__final.CATPart", 0
    Run "f_n_e20", "fresh", "s2_n_e20__final.CATPart", 0
    Run "f_o_e20", "fresh", "s2_o_e20__final.CATPart", 0
    Run "f_n_e21", "fresh", "s2_n_e21__final.CATPart", 0
    Run "f_o_e21", "fresh", "s2_o_e21__final.CATPart", 0
    Run "f_n_e22", "fresh", "s2_n_e22__final.CATPart", 0
    Run "f_o_e22", "fresh", "s2_o_e22__final.CATPart", 0
    Run "f_n_e23", "fresh", "s2_n_e23__final.CATPart", 0
    Run "f_o_e23", "fresh", "s2_o_e23__final.CATPart", 0
    Run "f_n_e24", "fresh", "s2_n_e24__final.CATPart", 0
    Run "f_o_e24", "fresh", "s2_o_e24__final.CATPart", 0
    Run "f_n_e25", "fresh", "s2_n_e25__final.CATPart", 0
    Run "f_o_e25", "fresh", "s2_o_e25__final.CATPart", 0
    Run "f_n_e26", "fresh", "s2_n_e26__final.CATPart", 0
    Run "f_o_e26", "fresh", "s2_o_e26__final.CATPart", 0
    Run "f_n_e27", "fresh", "s2_n_e27__final.CATPart", 0
    Run "f_o_e27", "fresh", "s2_o_e27__final.CATPart", 0
    Run "f_n_e28", "fresh", "s2_n_e28__final.CATPart", 0
    Run "f_o_e28", "fresh", "s2_o_e28__final.CATPart", 0
    Run "f_n_e29", "fresh", "s2_n_e29__final.CATPart", 0
    Run "f_o_e29", "fresh", "s2_o_e29__final.CATPart", 0
    Run "f_n_e30", "fresh", "s2_n_e30__final.CATPart", 0
    Run "f_o_e30", "fresh", "s2_o_e30__final.CATPart", 0
    Run "f_n_e31", "fresh", "s2_n_e31__final.CATPart", 0
    Run "f_o_e31", "fresh", "s2_o_e31__final.CATPart", 0
    Run "f_n_e32", "fresh", "s2_n_e32__final.CATPart", 0
    Run "f_o_e32", "fresh", "s2_o_e32__final.CATPart", 0
    Run "f_g_1", "fresh", "s2_g_1__final.CATPart", 0
    Run "f_g_2", "fresh", "s2_g_2__final.CATPart", 0
    Run "f_g_3", "fresh", "s2_g_3__final.CATPart", 0
    Run "f_g_4", "fresh", "s2_g_4__final.CATPart", 0
    Run "f_g_5", "fresh", "s2_g_5__final.CATPart", 0
    Run "f_g_6", "fresh", "s2_g_6__final.CATPart", 0
    Run "f_g_7", "fresh", "s2_g_7__final.CATPart", 0
    Run "f_g_8", "fresh", "s2_g_8__final.CATPart", 0
    Run "f_p_identity", "fresh", "s2_p_identity__final.CATPart", 0
    Run "f_p_pad", "fresh", "s2_p_pad__final.CATPart", 0
    Run "f_p_pocket", "fresh", "s2_p_pocket__final.CATPart", 0
    Run "f_p_radius1", "fresh", "s2_p_radius1__final.CATPart", 0
    Run "f_p_radius2", "fresh", "s2_p_radius2__final.CATPart", 0
    Run "f_p_hole", "fresh", "s2_p_hole__final.CATPart", 0
    Run "f_m_e01", "fresh", "s2_m_e01__final.CATPart", 0
    Run "f_m_e02", "fresh", "s2_m_e02__final.CATPart", 0
    Run "f_m_e03", "fresh", "s2_m_e03__final.CATPart", 0
    Run "f_m_e04", "fresh", "s2_m_e04__final.CATPart", 0
    Run "f_m_e05", "fresh", "s2_m_e05__final.CATPart", 0
    Run "f_m_e06", "fresh", "s2_m_e06__final.CATPart", 0
    Run "f_m_e07", "fresh", "s2_m_e07__final.CATPart", 0
    Run "f_m_e08", "fresh", "s2_m_e08__final.CATPart", 0
    Run "f_m_e09", "fresh", "s2_m_e09__final.CATPart", 0
    Run "f_m_e10", "fresh", "s2_m_e10__final.CATPart", 0
    Run "f_m_e11", "fresh", "s2_m_e11__final.CATPart", 0
    Run "f_m_e12", "fresh", "s2_m_e12__final.CATPart", 0
    Run "f_m_e13", "fresh", "s2_m_e13__final.CATPart", 0
    Run "f_m_e15", "fresh", "s2_m_e15__final.CATPart", 0
    Run "f_m_e16", "fresh", "s2_m_e16__final.CATPart", 0
    Run "f_m_e17", "fresh", "s2_m_e17__final.CATPart", 0
    Run "f_m_e18", "fresh", "s2_m_e18__final.CATPart", 0
    Run "f_m_e19", "fresh", "s2_m_e19__final.CATPart", 0
    Run "f_m_e20", "fresh", "s2_m_e20__final.CATPart", 0
    Run "f_m_e21", "fresh", "s2_m_e21__final.CATPart", 0
    Run "f_m_e22", "fresh", "s2_m_e22__final.CATPart", 0
    Run "f_m_e23", "fresh", "s2_m_e23__final.CATPart", 0
    Run "f_m_e24", "fresh", "s2_m_e24__final.CATPart", 0
    Run "f_m_e25", "fresh", "s2_m_e25__final.CATPart", 0
    Run "f_m_e26", "fresh", "s2_m_e26__final.CATPart", 0
    Run "f_m_e27", "fresh", "s2_m_e27__final.CATPart", 0
    Run "f_m_e28", "fresh", "s2_m_e28__final.CATPart", 0
    Run "f_m_e29", "fresh", "s2_m_e29__final.CATPart", 0
    Run "f_m_e30", "fresh", "s2_m_e30__final.CATPart", 0
    Run "f_m_e31", "fresh", "s2_m_e31__final.CATPart", 0
    Run "f_m_e32", "fresh", "s2_m_e32__final.CATPart", 0
    Run "f_a_control", "fresh", "s2_a_control__final.CATPart", 0
    Run "f_a_display", "fresh", "s2_a_display__final.CATPart", 0
    Run "f_a_behind", "fresh", "s2_a_behind__final.CATPart", 0
    Run "f_a_ahead", "fresh", "s2_a_ahead__final.CATPart", 0
    Run "f_a_pocket_off", "fresh", "s2_a_pocket_off__final.CATPart", 0
    Run "f_a_all_off", "fresh", "s2_a_all_off__final.CATPart", 0
    Run "f_a_pending", "fresh", "s2_a_pending__final.CATPart", 0
    Run "f_a_number", "fresh", "s2_a_number__final.CATPart", 0
    Run "f_a_empty", "fresh", "s2_a_empty__final.CATPart", 0
    Note "s" & Session & ".volume_source", VolumeSource
    If Blocked Then
        Note "s" & Session & ".result", "blocked"
        Tell "A part could not be closed. Close it without saving, then run the macro again."
    Else
        Note "result", "complete"
        Tell "Done. Zip the folder and send it."
    End If
End Sub

' Files in the folder that belong neither to the archive nor to this macro.
Function Strangers()
    Dim file, name, known
    Strangers = 0
    For Each file In Fso.GetFolder(Folder).Files
        name = LCase(file.Name)
        known = False
        If name = "session2_report.txt" Or name = "readme.txt" Then known = True
        If name = "k_session2.catscript" Or name = "k_session2.vbs" Then known = True
        ' What the macro writes, and reports of the optional CATDUA step.
        If Left(name, 3) = "s2_" Or Left(name, 6) = "catdua" Then known = True
        If Right(name, 8) = ".catpart" Then
            If name = "k5_13.catpart" Then known = True
            If (Left(name, 1) = "e" Or Left(name, 1) = "m") And Mid(name, 4, 1) = "_" Then known = True
            If (Left(name, 1) = "a" Or Left(name, 1) = "g") And Mid(name, 3, 1) = "_" Then known = True
        End If
        If Not known Then Strangers = Strangers + 1
    Next
End Function

' Which orientation of a pocket cuts into the plate of the first run. Once per session.
' Without an answer the default of CATIA is kept and the volumes show the result.
Sub Probe()
    Dim candidate, doc, removed, found
    On Error Resume Next
    found = False
    For candidate = -1 To 1
        If Not found Then
            Err.Clear
            removed = -1
            Set doc = CATIA.Documents.Add("Part")
            removed = BuildPlate(doc, candidate, "probe", True)
            If Err.Number <> 0 Then removed = -1
            Err.Clear
            doc.Close
            Note "s" & Session & ".probe" & (candidate + 1), Num(removed)
            If Abs(removed - 0.03944522025991649) < 0.0001 Then
                Direction = candidate
                found = True
            End If
        End If
    Next
    Err.Clear
    Note "s" & Session & ".direction", Num(Direction)
End Sub

' One case. An error inside ends this case and not the run.
Sub Run(id, kind, file, bytes)
    Dim failure, detail, path
    If Blocked Then Exit Sub
    If Done(id & ".begin=") Then
        If Not Done(id & ".end=") Then Note id & ".end", "crashed"
        Exit Sub
    End If
    path = ""
    If file <> "" Then
        path = Fso.BuildPath(Folder, file)
        If Not Fso.FileExists(path) Then
            If Not Done(id & ".skip=") Then Note id & ".skip", "no_input"
            Exit Sub
        End If
    End If
    Reason = ""
    Stage = "start"
    CurrentId = id
    Set Current = Nothing
    Set Feature = Nothing
    Note id & ".begin", "1"
    On Error Resume Next
    Select Case kind
        Case "harvest"
            HarvestBody id
        Case "native"
            NativeBody id, path, bytes
        Case "offline"
            OfflineBody id, path, bytes
        Case "ablate"
            AblateBody id, path, bytes
        Case "sweep"
            SweepBody id, path, bytes
        Case "patch"
            PatchBody id
        Case "mixed"
            MixedBody id, path, bytes
        Case "fresh"
            FreshBody id, path
    End Select
    failure = Err.Number
    detail = Err.Description
    On Error GoTo 0
    If failure = 0 Then
        Note id & ".end", "complete"
    Else
        If Reason = "" Then Reason = "operation_failed"
        Note id & ".stage", Stage
        Note id & ".reason", Reason
        Note id & ".error_number", Num(failure)
        Note id & ".error_text", Clean(detail)
        Park id
        Note id & ".end", "stopped"
    End If
End Sub

' After a failure the open part is saved under its own name and closed,
' so that the next case starts in an empty session.
Sub Park(id)
    On Error Resume Next
    If Not Current Is Nothing Then
        Current.SaveAs Fso.BuildPath(Folder, "s2_" & id & "__stopped.CATPart")
        Current.Close
    End If
    Err.Clear
    Set Current = Nothing
    If CATIA.Documents.Count <> 0 Then
        Blocked = True
        Note id & ".left_open", "true"
    End If
End Sub

' What CATIA shows of a part: the shapes of the main body, the solid and,
' if full, every parameter and every constraint of the sketches of the body.
Sub Observe(label, doc, full)
    Dim part, i, j, shape, value, items, sketch, constraint
    On Error Resume Next
    Err.Clear
    Set part = doc.Part
    Note label & ".shapes", Size(part, True)
    For i = 1 To part.MainBody.Shapes.Count
        Set shape = part.MainBody.Shapes.Item(i)
        value = "unreadable"
        value = Clean(shape.Name)
        Note label & ".shape" & i & ".name", value
        value = "unreadable"
        value = Flag(part.IsUpToDate(shape))
        Note label & ".shape" & i & ".up_to_date", value
        value = "unreadable"
        value = Flag(part.IsInactive(shape))
        Note label & ".shape" & i & ".inactive", value
        Err.Clear
    Next
    If full Then
        Set items = part.Parameters
        value = "unreadable"
        value = Num(items.Count)
        Note label & ".parameters", value
        For i = 1 To items.Count
            value = "unreadable"
            value = Clean(items.Item(i).Name)
            Note label & ".p" & i & ".name", value
            value = "unreadable"
            value = Clean(items.Item(i).ValueAsString())
            Note label & ".p" & i & ".value", value
            Err.Clear
        Next
        For i = 1 To part.MainBody.Sketches.Count
            Set sketch = part.MainBody.Sketches.Item(i)
            value = "unreadable"
            value = Clean(sketch.Name)
            Note label & ".k" & i & ".name", value
            value = "unreadable"
            value = Num(sketch.Constraints.Count)
            Note label & ".k" & i & ".constraints", value
            For j = 1 To sketch.Constraints.Count
                Set constraint = sketch.Constraints.Item(j)
                value = "unreadable"
                value = Num(constraint.Type)
                Note label & ".k" & i & ".c" & j & ".type", value
                value = "unreadable"
                value = Num(constraint.Mode)
                Note label & ".k" & i & ".c" & j & ".mode", value
                value = "none"
                value = Num(constraint.Dimension.Value)
                Note label & ".k" & i & ".c" & j & ".value", value
                Err.Clear
            Next
            Err.Clear
        Next
    End If
    Measure label, doc
    Err.Clear
End Sub

' Observe a state and save a copy of it.
Sub Keep(id, state, doc, full)
    Observe id & "." & state, doc, full
    doc.SaveAs Fso.BuildPath(Folder, "s2_" & id & "__" & state & ".CATPart")
    Note id & "." & state & ".saved", "done"
End Sub

' Open a part of the archive. A part with another byte size is not opened.
Function OpenInput(id, path, bytes)
    Stage = "open"
    If Fso.GetFile(path).Size <> bytes Then Halt "input_size"
    Note id & ".mark.open", "begin"
    Set OpenInput = CATIA.Documents.Open(path)
    Set Current = OpenInput
    Note id & ".open", "done"
End Function

' Close the part and open the copy that was saved last under this state.
Function Reopen(id, state, doc)
    Stage = "reopen"
    doc.Close
    Set Current = Nothing
    Note id & ".mark.reopen", "begin"
    Set Reopen = CATIA.Documents.Open(Fso.BuildPath(Folder, "s2_" & id & "__" & state & ".CATPart"))
    Set Current = Reopen
    Note id & ".reopen", "done"
End Function

' Stage 1. Build a part natively and save it built, pending, updated, reopened and switched off.
Sub HarvestBody(id)
    Dim doc, name
    Stage = "new"
    Set doc = CATIA.Documents.Add("Part")
    Set Current = doc
    Stage = "make"
    Note id & ".mark.make", "begin"
    Make Mid(id, 3), doc
    doc.Part.Update
    Note id & ".make", "done"
    Keep id, "built", doc, True
    Stage = "edit"
    Note id & ".mark.edit", "begin"
    Edit Mid(id, 3), doc
    Note id & ".edit", "done"
    ' Saved before any Update: the pending state.
    Keep id, "pending", doc, False
    Stage = "update"
    Note id & ".mark.update", "begin"
    doc.Part.Update
    Note id & ".update", "done"
    Keep id, "updated", doc, False
    If Feature Is Nothing Then Halt "no_feature"
    name = Feature.Name
    Set doc = Reopen(id, "updated", doc)
    Keep id, "reopened", doc, True
    Export id, "reopened", doc
    Stage = "off"
    Note id & ".mark.off", "begin"
    doc.Part.Inactivate doc.Part.MainBody.Shapes.Item(name)
    doc.Part.Update
    Note id & ".off", "done"
    Keep id, "off", doc, False
    Stage = "close"
    doc.Close
    Set Current = Nothing
End Sub

' Stage 2, first half. CATIA makes the edit on the original.
Sub NativeBody(id, path, bytes)
    Dim doc
    Set doc = OpenInput(id, path, bytes)
    Keep id, "opened", doc, True
    Readback id & ".opened", id, doc
    Stage = "update"
    Note id & ".mark.update", "begin"
    doc.Part.Update
    Note id & ".update", "done"
    Observe id & ".updated", doc, False
    Readback id & ".updated", id, doc
    Stage = "edit"
    Note id & ".mark.edit", "begin"
    EditPair id, doc
    Note id & ".edit", "done"
    Keep id, "pending", doc, False
    Readback id & ".pending", id, doc
    Stage = "edit_update"
    Note id & ".mark.edit_update", "begin"
    doc.Part.Update
    Note id & ".edit_update", "done"
    Keep id, "edited", doc, False
    Readback id & ".edited", id, doc
    Set doc = Reopen(id, "edited", doc)
    Keep id, "final", doc, True
    Readback id & ".final", id, doc
    Export id, "final", doc
    Stage = "close"
    doc.Close
    Set Current = Nothing
End Sub

' Stage 2, second half. CATIA opens the part that the offline editor made.
Sub OfflineBody(id, path, bytes)
    Dim doc
    Set doc = OpenInput(id, path, bytes)
    Observe id & ".opened", doc, True
    Readback id & ".opened", id, doc
    Stage = "update"
    Note id & ".mark.update", "begin"
    doc.Part.Update
    Note id & ".update", "done"
    Keep id, "updated", doc, False
    Readback id & ".updated", id, doc
    Set doc = Reopen(id, "updated", doc)
    Keep id, "final", doc, True
    Readback id & ".final", id, doc
    Export id, "final", doc
    Stage = "close"
    doc.Close
    Set Current = Nothing
End Sub

' Stage 3. A copy of the plate whose streams disagree. Six states, each saved.
Sub AblateBody(id, path, bytes)
    Dim doc, part, pad, pocket, constraint, scale
    Set doc = OpenInput(id, path, bytes)
    Stage = "tree"
    Set part = doc.Part
    If Not Has(part, "Pad_Block") Then Halt "feature_missing"
    If Not Has(part, "Pocket_Circle") Then Halt "feature_missing"
    Set pad = part.MainBody.Shapes.Item("Pad_Block")
    Set pocket = part.MainBody.Shapes.Item("Pocket_Circle")
    Snapshot id & ".opened", doc
    Store id, "opened", doc
    Stage = "update"
    Note id & ".mark.update", "begin"
    part.Update
    Note id & ".update", "done"
    Snapshot id & ".updated", doc
    Store id, "updated", doc
    ' Pad on, pocket off. For a part without a body this builds the pad alone.
    Stage = "off"
    Note id & ".mark.off", "begin"
    If part.IsInactive(pad) Then part.Activate pad
    If Not part.IsInactive(pocket) Then part.Inactivate pocket
    part.Update
    Note id & ".off", "done"
    Snapshot id & ".off", doc
    Store id, "off", doc
    ' Pocket on again. That forces CATIA to rebuild it.
    Stage = "rebuild"
    Note id & ".mark.rebuild", "begin"
    part.Activate pocket
    part.Update
    Note id & ".rebuild", "done"
    Snapshot id & ".rebuilt", doc
    Store id, "rebuilt", doc
    ' A radius that no part stores.
    Stage = "edit"
    Note id & ".mark.edit", "begin"
    Set constraint = pocket.Sketch.Constraints.Item(1)
    scale = 1
    If Abs(constraint.Dimension.Value - 2 * CircleRadius(pocket.Sketch)) < 0.001 Then scale = 2
    constraint.Dimension.Value = 20.0 * scale
    part.Update
    Note id & ".edit", "done"
    Snapshot id & ".edited", doc
    Store id, "edited", doc
    Set doc = Reopen(id, "edited", doc)
    Snapshot id & ".final", doc
    Store id, "final", doc
    Stage = "close"
    doc.Close
    Set Current = Nothing
End Sub

Sub Store(id, state, doc)
    doc.SaveAs Fso.BuildPath(Folder, "s2_" & id & "__" & state & ".CATPart")
    Note id & "." & state & ".saved", "done"
End Sub

' Stage 4. After a restart: open a final save, look and close it unchanged.
Sub FreshBody(id, path)
    Dim doc
    Stage = "open"
    Note id & ".mark.open", "begin"
    Set doc = CATIA.Documents.Open(path)
    Set Current = doc
    Note id & ".open", "done"
    Observe id & ".fresh", doc, True
    Readback id & ".fresh", id, doc
    Stage = "close"
    doc.Close
    Set Current = Nothing
End Sub

' H-146, test 3. A plate with values that no other part has. The pocket is switched
' off and on, so that CATIA has to build it from the specification.
Sub SweepBody(id, path, bytes)
    Dim doc, part, pocket
    Set doc = OpenInput(id, path, bytes)
    Stage = "tree"
    Set part = doc.Part
    If Not Has(part, "Pocket_Circle") Then Halt "feature_missing"
    Set pocket = part.MainBody.Shapes.Item("Pocket_Circle")
    Observe id & ".opened", doc, True
    Stage = "update"
    Note id & ".mark.update", "begin"
    part.Update
    Note id & ".update", "done"
    Keep id, "updated", doc, False
    Stage = "off"
    Note id & ".mark.off", "begin"
    part.Inactivate pocket
    part.Update
    Note id & ".off", "done"
    Observe id & ".off", doc, False
    Stage = "rebuild"
    Note id & ".mark.rebuild", "begin"
    part.Activate pocket
    part.Update
    Note id & ".rebuild", "done"
    Keep id, "rebuilt", doc, False
    Set doc = Reopen(id, "rebuilt", doc)
    Keep id, "final", doc, True
    Export id, "final", doc
    Stage = "close"
    doc.Close
    Set Current = Nothing
End Sub

' H-146, test 1. The specification holds the new value, the stored solid the old one.
' Three steps, each stronger than the one before: a plain update, the dimension set
' to its own value, and every feature switched off and on.
Sub MixedBody(id, path, bytes)
    Dim doc
    Set doc = OpenInput(id, path, bytes)
    Keep id, "opened", doc, True
    Readback id & ".opened", id, doc
    Climb id, doc
End Sub

' H-146, test 2. CATIA builds a part and saves it. The macro changes a number in a
' copy of the file and CATIA opens the copy.
Sub PatchBody(id)
    Dim doc, source, target
    Stage = "new"
    Set doc = CATIA.Documents.Add("Part")
    Set Current = doc
    Stage = "make"
    Note id & ".mark.make", "begin"
    BuildPatch id, doc
    doc.Part.Update
    Note id & ".make", "done"
    Keep id, "built", doc, True
    Readback id & ".built", id, doc
    Stage = "close"
    doc.Close
    Set Current = Nothing
    Stage = "patch"
    Note id & ".mark.patch", "begin"
    source = Fso.BuildPath(Folder, "s2_" & id & "__built.CATPart")
    target = Fso.BuildPath(Folder, "s2_" & id & "__patched.CATPart")
    PatchCase id, source, target
    Note id & ".patch", "done"
    Stage = "open"
    Note id & ".mark.open", "begin"
    Set doc = CATIA.Documents.Open(target)
    Set Current = doc
    Note id & ".open", "done"
    Observe id & ".opened", doc, True
    Readback id & ".opened", id, doc
    Climb id, doc
End Sub

' The three steps and the save after them, shared by tests 1 and 2.
Sub Climb(id, doc)
    Stage = "update"
    Note id & ".mark.update", "begin"
    doc.Part.Update
    Note id & ".update", "done"
    Keep id, "updated", doc, False
    Readback id & ".updated", id, doc
    Stage = "touch"
    Attempt id, "touch", doc
    Keep id, "touched", doc, False
    Readback id & ".touched", id, doc
    Stage = "force"
    Attempt id, "force", doc
    Keep id, "rebuilt", doc, False
    Readback id & ".rebuilt", id, doc
    Set doc = Reopen(id, "rebuilt", doc)
    Keep id, "final", doc, True
    Readback id & ".final", id, doc
    Export id, "final", doc
    Stage = "close"
    doc.Close
    Set Current = Nothing
End Sub

' One step of the climb. If it fails the report says so and the case goes on.
Sub Attempt(id, what, doc)
    Dim failure, detail
    Note id & ".mark." & what, "begin"
    On Error Resume Next
    Err.Clear
    If what = "touch" Then
        Touch id, doc
    Else
        Force doc
    End If
    If Err.Number = 0 Then doc.Part.Update
    failure = Err.Number
    detail = Err.Description
    Err.Clear
    On Error GoTo 0
    Reason = ""
    If failure = 0 Then
        Note id & "." & what, "done"
    Else
        Note id & "." & what, "failed"
        Note id & "." & what & "_error", Clean(detail)
    End If
End Sub

' Switch every feature of the main body off, from the last to the first, and on again.
Sub Force(doc)
    Dim part, shapes, i
    Set part = doc.Part
    Set shapes = part.MainBody.Shapes
    For i = shapes.Count To 1 Step -1
        If Not part.IsInactive(shapes.Item(i)) Then part.Inactivate shapes.Item(i)
    Next
    part.Update
    For i = 1 To shapes.Count
        If part.IsInactive(shapes.Item(i)) Then part.Activate shapes.Item(i)
    Next
End Sub

' Set every constraint of one type in a sketch to the value it has.
Sub TouchSketch(sketch, kind)
    Dim i, constraint, value
    For i = 1 To sketch.Constraints.Count
        Set constraint = sketch.Constraints.Item(i)
        If constraint.Type = kind Then
            value = Empty
            On Error Resume Next
            value = constraint.Dimension.Value
            Err.Clear
            On Error GoTo 0
            If Not IsEmpty(value) Then constraint.Dimension.Value = value
        End If
    Next
End Sub

' H-146, test 4. A STEP file of the state, if this installation can write one.
Sub Export(id, state, doc)
    Dim failure, detail
    On Error Resume Next
    Err.Clear
    doc.ExportData Fso.BuildPath(Folder, "s2_" & id & "__" & state & ".stp"), "stp"
    failure = Err.Number
    detail = Err.Description
    Err.Clear
    On Error GoTo 0
    If failure = 0 Then
        Note id & "." & state & ".step", "done"
    Else
        Note id & "." & state & ".step", "failed"
        Note id & "." & state & ".step_error", Clean(detail)
    End If
End Sub

' Copy a file and replace bytes in the copy: the first occurrences of the old eight
' bytes, as many as asked. The copy is read back. The source is never written.
Sub PatchFile(id, source, target, oldDigits, newDigits, wanted, oldHalf, newHalf)
    Dim text, size, old, fresh, hits, form, out, at, made, back
    size = Fso.GetFile(source).Size
    text = ReadBytes(source)
    Note id & ".patch.method", Patcher
    Note id & ".patch.bytes", Num(size)
    If Len(text) <> size Then Halt "patcher_not_faithful"
    old = FromDigits(oldDigits)
    fresh = FromDigits(newDigits)
    form = "value"
    hits = Places(text, old)
    If hits = 0 And oldHalf <> "" Then
        old = FromDigits(oldHalf)
        fresh = FromDigits(newHalf)
        form = "half"
        hits = Places(text, old)
    End If
    Note id & ".patch.form", form
    Note id & ".patch.occurrences", Num(hits)
    Note id & ".patch.offsets", Trim(Found)
    If hits < wanted Then Halt "value_not_found"
    out = text
    at = 1
    made = 0
    Do While made < wanted
        at = InStr(at, out, old, 0)
        out = Left(out, at - 1) & fresh & Mid(out, at + Len(old))
        at = at + Len(old)
        made = made + 1
    Loop
    If Len(out) <> size Then Halt "patcher_not_faithful"
    WriteBytes target, out
    back = ReadBytes(target)
    If Fso.GetFile(target).Size <> size Then Halt "patcher_not_faithful"
    If Len(back) <> Len(out) Or InStr(1, back, out, 0) <> 1 Then Halt "patcher_not_faithful"
    Note id & ".patch.replaced", Num(made)
End Sub

' How often a byte string occurs. Found holds the first offsets, counted from 0.
Function Places(text, pattern)
    Dim at, n
    n = 0
    Found = ""
    at = InStr(1, text, pattern, 0)
    Do While at > 0
        n = n + 1
        If n <= 24 Then Found = Found & " " & Num(at - 1)
        at = InStr(at + 1, text, pattern, 0)
    Loop
    Places = n
End Function

' Bytes below 128 from their hexadecimal digits.
Function FromDigits(digits)
    Dim i
    FromDigits = ""
    For i = 1 To Len(digits) Step 2
        FromDigits = FromDigits & Chr(CLng("&H" & Mid(digits, i, 2)))
    Next
End Function

' A file as a string with one character for each byte. ADODB reads any byte on any
' machine. Without it the file system object is used, which is faithful only with
' a single-byte code page: PatchFile compares the length with the file size.
Sub ChoosePatcher()
    Dim stream
    Patcher = "fso"
    On Error Resume Next
    Err.Clear
    Set stream = CreateObject("ADODB.Stream")
    stream.Type = 2
    stream.Charset = "iso-8859-1"
    stream.Open
    If Err.Number = 0 Then Patcher = "adodb"
    stream.Close
    Err.Clear
    On Error GoTo 0
End Sub

Function ReadBytes(path)
    Dim stream, file
    If Patcher = "" Then ChoosePatcher
    If Patcher = "adodb" Then
        Set stream = CreateObject("ADODB.Stream")
        stream.Type = 2
        stream.Charset = "iso-8859-1"
        stream.Open
        stream.LoadFromFile path
        ReadBytes = stream.ReadText(-1)
        stream.Close
    Else
        Set file = Fso.OpenTextFile(path, 1, False, 0)
        ReadBytes = file.Read(Fso.GetFile(path).Size)
        file.Close
    End If
End Function

' Writes a new file. An existing file is an error.
Sub WriteBytes(path, text)
    Dim stream, file
    If Fso.FileExists(path) Then Halt "target_exists"
    If Patcher = "adodb" Then
        Set stream = CreateObject("ADODB.Stream")
        stream.Type = 2
        stream.Charset = "iso-8859-1"
        stream.Open
        stream.WriteText text
        stream.SaveToFile path, 1
        stream.Close
    Else
        Set file = Fso.CreateTextFile(path, False, False)
        file.Write text
        file.Close
    End If
End Sub

' Set the constraint of a sketch that has this type and this value. A radius
' may be stored as a diameter. Without a match by type any constraint with
' the value is taken and the report says which type it had. The report also
' says how many constraints matched: with more than one the first is taken.
Sub SetConstraint(id, sketch, kind, old, fresh)
    Dim i, pass, constraint, value, factor, hits, chosen, scale
    For pass = 1 To 2
        hits = 0
        For i = 1 To sketch.Constraints.Count
            Set constraint = sketch.Constraints.Item(i)
            value = Empty
            On Error Resume Next
            value = constraint.Dimension.Value
            Err.Clear
            On Error GoTo 0
            If Not IsEmpty(value) And (pass = 2 Or constraint.Type = kind) Then
                factor = 0
                If Abs(value - old) < 0.001 Then factor = 1
                If factor = 0 And kind = 14 And Abs(value - 2 * old) < 0.001 Then factor = 2
                If factor > 0 Then
                    hits = hits + 1
                    If hits = 1 Then
                        chosen = i
                        scale = factor
                    End If
                End If
            End If
        Next
        If hits > 0 Then
            Set constraint = sketch.Constraints.Item(chosen)
            Note id & ".constraint_index", Num(chosen)
            Note id & ".constraint_type", Num(constraint.Type)
            Note id & ".constraint_factor", Num(scale)
            Note id & ".constraint_candidates", Num(hits)
            constraint.Dimension.Value = fresh * scale
            Exit Sub
        End If
    Next
    Halt "constraint_not_found"
End Sub

' The values of all constraints of one type in a sketch, in their order.
Function Listed(sketch, kind)
    Dim i, constraint, value
    Listed = ""
    For i = 1 To sketch.Constraints.Count
        Set constraint = sketch.Constraints.Item(i)
        If constraint.Type = kind Then
            value = Empty
            On Error Resume Next
            value = constraint.Dimension.Value
            Err.Clear
            On Error GoTo 0
            If Not IsEmpty(value) Then Listed = Listed & " " & Num(value)
        End If
    Next
    Listed = Trim(Listed)
    If Listed = "" Then Listed = "none"
End Function

' The edit of one pair, as its record in state/h144.json describes it.
Sub EditPair(id, doc)
    Dim target
    Select Case id
        Case "n_e01"
            SetConstraint id, doc.Part.MainBody.Shapes.Item("Pocket_Circle").Sketch, 14, 15.0, 18.0
        Case "n_e02"
            Set target = doc.Part.MainBody.Shapes.Item("Pocket_Circle").FirstLimit.Dimension
            If Abs(target.Value - 10.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 12.0
        Case "n_e03"
            Set target = doc.Part.MainBody.Shapes.Item("Pad_Block").FirstLimit.Dimension
            If Abs(target.Value - 16.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 20.0
        Case "n_e04"
            Set target = doc.Part.MainBody.Shapes.Item("Pocket_Rect").FirstLimit.Dimension
            If Abs(target.Value - 10.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 12.0
        Case "n_e05"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Blind").Diameter
            If Abs(target.Value - 14.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 16.0
        Case "n_e06"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Blind").BottomLimit.Dimension
            If Abs(target.Value - 9.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 11.0
        Case "n_e07"
            Set target = doc.Part.MainBody.Shapes.Item("Pad_Block").FirstLimit.Dimension
            If Abs(target.Value - 16.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 20.0
        Case "n_e08"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Through").Diameter
            If Abs(target.Value - 14.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 16.0
        Case "n_e09"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Counterbored").Diameter
            If Abs(target.Value - 10.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 12.0
        Case "n_e10"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Counterbored").BottomLimit.Dimension
            If Abs(target.Value - 15.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 17.0
        Case "n_e11"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Counterbored").HeadDiameter
            If Abs(target.Value - 18.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 20.0
        Case "n_e12"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Counterbored").HeadDepth
            If Abs(target.Value - 5.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 7.0
        Case "n_e13"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Metric").BottomLimit.Dimension
            If Abs(target.Value - 15.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 17.0
        Case "n_e14"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Metric").ThreadDepth
            If Abs(target.Value - 10.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 12.0
        Case "n_e15"
            Set target = doc.Part.MainBody.Shapes.Item("Pad_Block").FirstLimit.Dimension
            If Abs(target.Value - 25.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 27.0
        Case "n_e16"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Blind").Diameter
            If Abs(target.Value - 10.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 12.0
        Case "n_e17"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Blind").BottomLimit.Dimension
            If Abs(target.Value - 12.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 16.0
        Case "n_e18"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Through").Diameter
            If Abs(target.Value - 10.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 14.0
        Case "n_e19"
            Set target = doc.Part.MainBody.Shapes.Item("Pad_Block").FirstLimit.Dimension
            If Abs(target.Value - 25.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 27.0
        Case "n_e20"
            SetConstraint id, doc.Part.MainBody.Shapes.Item("Pocket_Circle").Sketch, 14, 15.0, 18.0
        Case "n_e21"
            Set target = doc.Part.MainBody.Shapes.Item("Pocket_Circle").FirstLimit.Dimension
            If Abs(target.Value - 10.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 16.0
        Case "n_e22"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Through").Diameter
            If Abs(target.Value - 10.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 14.0
        Case "n_e23"
            Set target = doc.Part.MainBody.Shapes.Item("Pad_Block").FirstLimit.Dimension
            If Abs(target.Value - 25.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 27.0
        Case "n_e24"
            SetConstraint id, doc.Part.MainBody.Shapes.Item("Pocket_Circle").Sketch, 14, 15.0, 18.0
        Case "n_e25"
            Set target = doc.Part.MainBody.Shapes.Item("Pocket_Circle").FirstLimit.Dimension
            If Abs(target.Value - 10.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 16.0
        Case "n_e26"
            Set target = doc.Part.MainBody.Shapes.Item("Bore_Through").Diameter
            If Abs(target.Value - 10.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 14.0
        Case "n_e27"
            SetConstraint id, doc.Part.MainBody.Shapes.Item("Bore_Through").Sketch, 1, 55.0, 50.0
        Case "n_e28"
            SetConstraint id, doc.Part.MainBody.Shapes.Item("Bore_Through").Sketch, 1, 25.0, 20.0
        Case "n_e29"
            Set target = doc.Part.MainBody.Shapes.Item("Pad_Block").FirstLimit.Dimension
            If Abs(target.Value - 16.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 22.0
        Case "n_e30"
            Set target = doc.Part.MainBody.Shapes.Item("Pocket_Rect").FirstLimit.Dimension
            If Abs(target.Value - 14.0) > 0.001 Then Halt "unexpected_value"
            target.Value = 11.0
        Case "n_e31"
            SetConstraint id, doc.Part.MainBody.Shapes.Item("Pocket_Circle").Sketch, 14, 5.0, 4.0
        Case "n_e32"
            SetConstraint id, doc.Part.MainBody.Shapes.Item("Pocket_Circle").Sketch, 1, 78.0, 63.0
        Case Else
            Halt "unknown_pair"
    End Select
End Sub

' The dimension of a case as CATIA holds it now, read the way the edit reaches it.
' The solid cannot show every edit: a thread depth changes no mass.
Sub Readback(label, id, doc)
    Dim shape, value
    On Error Resume Next
    Err.Clear
    value = "unreadable"
    Select Case id
        Case "n_e01", "o_e01", "m_e01", "f_n_e01", "f_o_e01", "f_m_e01"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            value = Listed(shape.Sketch, 14)
        Case "n_e02", "o_e02", "m_e02", "f_n_e02", "f_o_e02", "f_m_e02"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "n_e03", "o_e03", "m_e03", "f_n_e03", "f_o_e03", "f_m_e03"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "n_e04", "o_e04", "m_e04", "f_n_e04", "f_o_e04", "f_m_e04"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Rect")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "n_e05", "o_e05", "m_e05", "f_n_e05", "f_o_e05", "f_m_e05"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Blind")
            value = Num(shape.Diameter.Value)
        Case "n_e06", "o_e06", "m_e06", "f_n_e06", "f_o_e06", "f_m_e06"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Blind")
            value = Num(shape.BottomLimit.Dimension.Value)
        Case "n_e07", "o_e07", "m_e07", "f_n_e07", "f_o_e07", "f_m_e07"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "n_e08", "o_e08", "m_e08", "f_n_e08", "f_o_e08", "f_m_e08"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Through")
            value = Num(shape.Diameter.Value)
        Case "n_e09", "o_e09", "m_e09", "f_n_e09", "f_o_e09", "f_m_e09"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Counterbored")
            value = Num(shape.Diameter.Value)
        Case "n_e10", "o_e10", "m_e10", "f_n_e10", "f_o_e10", "f_m_e10"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Counterbored")
            value = Num(shape.BottomLimit.Dimension.Value)
        Case "n_e11", "o_e11", "m_e11", "f_n_e11", "f_o_e11", "f_m_e11"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Counterbored")
            value = Num(shape.HeadDiameter.Value)
        Case "n_e12", "o_e12", "m_e12", "f_n_e12", "f_o_e12", "f_m_e12"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Counterbored")
            value = Num(shape.HeadDepth.Value)
        Case "n_e13", "o_e13", "m_e13", "f_n_e13", "f_o_e13", "f_m_e13"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Metric")
            value = Num(shape.BottomLimit.Dimension.Value)
        Case "n_e14", "o_e14", "f_n_e14", "f_o_e14"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Metric")
            value = Num(shape.ThreadDepth.Value)
        Case "n_e15", "o_e15", "m_e15", "f_n_e15", "f_o_e15", "f_m_e15"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "n_e16", "o_e16", "m_e16", "f_n_e16", "f_o_e16", "f_m_e16"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Blind")
            value = Num(shape.Diameter.Value)
        Case "n_e17", "o_e17", "m_e17", "f_n_e17", "f_o_e17", "f_m_e17"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Blind")
            value = Num(shape.BottomLimit.Dimension.Value)
        Case "n_e18", "o_e18", "m_e18", "f_n_e18", "f_o_e18", "f_m_e18"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Through")
            value = Num(shape.Diameter.Value)
        Case "n_e19", "o_e19", "m_e19", "f_n_e19", "f_o_e19", "f_m_e19"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "n_e20", "o_e20", "m_e20", "f_n_e20", "f_o_e20", "f_m_e20"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            value = Listed(shape.Sketch, 14)
        Case "n_e21", "o_e21", "m_e21", "f_n_e21", "f_o_e21", "f_m_e21"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "n_e22", "o_e22", "m_e22", "f_n_e22", "f_o_e22", "f_m_e22"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Through")
            value = Num(shape.Diameter.Value)
        Case "n_e23", "o_e23", "m_e23", "f_n_e23", "f_o_e23", "f_m_e23"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "n_e24", "o_e24", "m_e24", "f_n_e24", "f_o_e24", "f_m_e24"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            value = Listed(shape.Sketch, 14)
        Case "n_e25", "o_e25", "m_e25", "f_n_e25", "f_o_e25", "f_m_e25"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "n_e26", "o_e26", "m_e26", "f_n_e26", "f_o_e26", "f_m_e26"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Through")
            value = Num(shape.Diameter.Value)
        Case "n_e27", "o_e27", "m_e27", "f_n_e27", "f_o_e27", "f_m_e27"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Through")
            value = Listed(shape.Sketch, 1)
        Case "n_e28", "o_e28", "m_e28", "f_n_e28", "f_o_e28", "f_m_e28"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Through")
            value = Listed(shape.Sketch, 1)
        Case "n_e29", "o_e29", "m_e29", "f_n_e29", "f_o_e29", "f_m_e29"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "n_e30", "o_e30", "m_e30", "f_n_e30", "f_o_e30", "f_m_e30"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Rect")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "n_e31", "o_e31", "m_e31", "f_n_e31", "f_o_e31", "f_m_e31"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            value = Listed(shape.Sketch, 14)
        Case "n_e32", "o_e32", "m_e32", "f_n_e32", "f_o_e32", "f_m_e32"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            value = Listed(shape.Sketch, 1)
        Case "p_identity", "f_p_identity"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "p_pad", "f_p_pad"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "p_pocket", "f_p_pocket"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            value = Num(shape.FirstLimit.Dimension.Value)
        Case "p_radius1", "f_p_radius1"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            value = Listed(shape.Sketch, 14)
        Case "p_radius2", "f_p_radius2"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            value = Listed(shape.Sketch, 14)
        Case "p_hole", "f_p_hole"
            Set shape = doc.Part.MainBody.Shapes.Item("Hole_Test")
            value = Num(shape.Diameter.Value)
        Case Else
            Exit Sub
    End Select
    Note label & ".dim", value
    Err.Clear
End Sub

' Set the dimension of a case to the value it has. CATIA then holds the feature
' for changed.
Sub Touch(id, doc)
    Dim shape, target
    Select Case id
        Case "m_e01"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            TouchSketch shape.Sketch, 14
        Case "m_e02"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "m_e03"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "m_e04"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Rect")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "m_e05"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Blind")
            Set target = shape.Diameter
            target.Value = target.Value
        Case "m_e06"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Blind")
            Set target = shape.BottomLimit.Dimension
            target.Value = target.Value
        Case "m_e07"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "m_e08"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Through")
            Set target = shape.Diameter
            target.Value = target.Value
        Case "m_e09"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Counterbored")
            Set target = shape.Diameter
            target.Value = target.Value
        Case "m_e10"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Counterbored")
            Set target = shape.BottomLimit.Dimension
            target.Value = target.Value
        Case "m_e11"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Counterbored")
            Set target = shape.HeadDiameter
            target.Value = target.Value
        Case "m_e12"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Counterbored")
            Set target = shape.HeadDepth
            target.Value = target.Value
        Case "m_e13"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Metric")
            Set target = shape.BottomLimit.Dimension
            target.Value = target.Value
        Case "m_e15"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "m_e16"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Blind")
            Set target = shape.Diameter
            target.Value = target.Value
        Case "m_e17"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Blind")
            Set target = shape.BottomLimit.Dimension
            target.Value = target.Value
        Case "m_e18"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Through")
            Set target = shape.Diameter
            target.Value = target.Value
        Case "m_e19"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "m_e20"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            TouchSketch shape.Sketch, 14
        Case "m_e21"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "m_e22"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Through")
            Set target = shape.Diameter
            target.Value = target.Value
        Case "m_e23"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "m_e24"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            TouchSketch shape.Sketch, 14
        Case "m_e25"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "m_e26"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Through")
            Set target = shape.Diameter
            target.Value = target.Value
        Case "m_e27"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Through")
            TouchSketch shape.Sketch, 1
        Case "m_e28"
            Set shape = doc.Part.MainBody.Shapes.Item("Bore_Through")
            TouchSketch shape.Sketch, 1
        Case "m_e29"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "m_e30"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Rect")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "m_e31"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            TouchSketch shape.Sketch, 14
        Case "m_e32"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            TouchSketch shape.Sketch, 1
        Case "p_identity"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "p_pad"
            Set shape = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "p_pocket"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            Set target = shape.FirstLimit.Dimension
            target.Value = target.Value
        Case "p_radius1"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            TouchSketch shape.Sketch, 14
        Case "p_radius2"
            Set shape = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            TouchSketch shape.Sketch, 14
        Case "p_hole"
            Set shape = doc.Part.MainBody.Shapes.Item("Hole_Test")
            Set target = shape.Diameter
            target.Value = target.Value
        Case Else
            Halt "no_access"
    End Select
End Sub

' The parts of test 2, each with one length that occurs nowhere else in it.
Sub BuildPatch(id, doc)
    Select Case id
        Case "p_identity"
            Set Pad = Slab(doc, -50.0, -30.0, 50.0, 30.0, 20.0, "Block")
        Case "p_pad"
            Set Pad = Slab(doc, -50.0, -30.0, 50.0, 30.0, 23.4375, "Block")
        Case "p_pocket"
            Set Pocket = Plate(doc, 60.0, 40.0, 20.0, 12.0, 6.3125)
        Case "p_radius1"
            Set Pocket = Plate(doc, 60.0, 40.0, 20.0, 11.5625, 8.0)
        Case "p_radius2"
            Set Pocket = Plate(doc, 60.0, 40.0, 20.0, 11.5625, 8.0)
        Case "p_hole"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.Diameter.Value = 11.0625
        Case Else
            Halt "unknown_patch"
    End Select
End Sub

' The bytes of that length as a little-endian double, old and new.
Sub PatchCase(id, source, target)
    Select Case id
        Case "p_identity"
            PatchFile id, source, target, "0000000000003440", "0000000000003440", 0, "", ""
        Case "p_pad"
            PatchFile id, source, target, "0000000000703740", "0000000000703b40", 1, "", ""
        Case "p_pocket"
            PatchFile id, source, target, "0000000000401940", "0000000000202340", 1, "", ""
        Case "p_radius1"
            PatchFile id, source, target, "0000000000202740", "0000000000202240", 1, "", ""
        Case "p_radius2"
            PatchFile id, source, target, "0000000000202740", "0000000000202240", 2, "", ""
        Case "p_hole"
            PatchFile id, source, target, "0000000000202640", "0000000000202140", 1, "0000000000201640", "0000000000201140"
        Case Else
            Halt "unknown_patch"
    End Select
End Sub

' Build the part of one specimen. Feature becomes what is switched off at the end.
Sub Make(id, doc)
    Select Case id
        Case "pad_len"
            Set Pad = Base(doc)
            Set Feature = Pad
        Case "pad_second"
            Set Pad = Base(doc)
            Pad.SecondLimit.Dimension.Value = 5.0
            Set Feature = Pad
        Case "pad_sym"
            Set Pad = Base(doc)
            Pad.IsSymmetric = True
            Set Feature = Pad
        Case "twin_pad"
            BuildPlate doc, Direction, id, True
            Set Pad = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set Pocket = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            Set Feature = Pocket
        Case "pocket_depth"
            BuildPlate doc, Direction, id, True
            Set Pad = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set Pocket = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            Set Feature = Pocket
        Case "pocket_through"
            BuildPlate doc, Direction, id, True
            Set Pad = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set Pocket = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            Set Feature = Pocket
        Case "circle_radius"
            BuildPlate doc, Direction, id, True
            Set Pad = doc.Part.MainBody.Shapes.Item("Pad_Block")
            Set Pocket = doc.Part.MainBody.Shapes.Item("Pocket_Circle")
            Set Feature = Pocket
        Case "plate_big"
            Set Pocket = Plate(doc, 100.0, 60.0, 30.0, 25.0, 12.0)
            Set Feature = Pocket
        Case "hole_blind"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Set Feature = Hole
        Case "hole_depth"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Set Feature = Hole
        Case "hole_v"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.BottomType = 1
            Hole.BottomAngle.Value = 120.0
            Set Feature = Hole
        Case "hole_through"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.BottomLimit.LimitMode = 2
            Set Feature = Hole
        Case "hole_cbore"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.Type = 2
            Hole.HeadDiameter.Value = 18.0
            Hole.HeadDepth.Value = 5.0
            Set Feature = Hole
        Case "hole_csink"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.Type = 3
            Hole.HeadAngle.Value = 90.0
            Hole.HeadDepth.Value = 3.0
            Set Feature = Hole
        Case "hole_cdrill"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.Type = 4
            Hole.HeadDiameter.Value = 18.0
            Hole.HeadDepth.Value = 5.0
            Hole.HeadAngle.Value = 120.0
            Set Feature = Hole
        Case "hole_taper"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.Type = 1
            Set Feature = Hole
        Case "hole_thread"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Hole.Diameter.Value = 8.376
            Hole.ThreadingMode = 0
            Hole.ThreadDiameter.Value = 10.0
            Hole.ThreadPitch.Value = 1.5
            Hole.ThreadDepth.Value = 8.0
            Set Feature = Hole
        Case "hole_moved"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Set Feature = Hole
        Case "shaft"
            Set Extra = Ring(doc)
            Set Feature = Extra
        Case "pattern_rect"
            Set Pad = Base(doc)
            Set Hole = NewHole(doc, 0.0, 0.0, 10.0)
            Set Extra = doc.Part.ShapeFactory.AddNewRectPattern(Hole, 3, 2, 15.0, 10.0, 1, 1, doc.Part.CreateReferenceFromObject(doc.Part.OriginElements.PlaneYZ), doc.Part.CreateReferenceFromObject(doc.Part.OriginElements.PlaneZX), True, True, 0.0)
            Extra.Name = "Pattern_Test"
            Set Feature = Extra
        Case "mirror"
            Set Pad = Slab(doc, 10.0, -30.0, 60.0, 30.0, 20.0, "Block")
            Set Extra = doc.Part.ShapeFactory.AddNewMirror(doc.Part.CreateReferenceFromObject(doc.Part.OriginElements.PlaneYZ))
            Extra.Name = "Mirror_Test"
            Set Feature = Extra
        Case "boolean_add"
            Set Pad = Base(doc)
            Set Tool = SecondBody(doc, 30.0)
            Set Extra = doc.Part.ShapeFactory.AddNewAdd(Tool)
            Set Feature = Extra
        Case "boolean_remove"
            Set Pad = Base(doc)
            Set Tool = SecondBody(doc, 10.0)
            Set Extra = doc.Part.ShapeFactory.AddNewRemove(Tool)
            Set Feature = Extra
        Case "fillet"
            Set Pad = Base(doc)
            Set Extra = doc.Part.ShapeFactory.AddNewSolidEdgeFilletWithConstantRadius(doc.Part.CreateReferenceFromName(""), 1, 3.0)
            Extra.AddObjectToFillet doc.Part.CreateReferenceFromBRepName("RSur:(Face:(Brp:(Pad_Block;2);None:();Cf11:());WithTemporaryBody;WithoutBuildError;WithSelectingFeatureSupport;MFBRepVersion_CXR15)", Pad)
            Extra.Name = "Fillet_Test"
            Set Feature = Extra
        Case "chamfer"
            Set Pad = Base(doc)
            Set Extra = doc.Part.ShapeFactory.AddNewChamfer(doc.Part.CreateReferenceFromName(""), 0, 1, 0, 2.0, 45.0)
            Extra.AddElementToChamfer doc.Part.CreateReferenceFromBRepName("RSur:(Face:(Brp:(Pad_Block;2);None:();Cf11:());WithTemporaryBody;WithoutBuildError;WithSelectingFeatureSupport;MFBRepVersion_CXR15)", Pad)
            Extra.Name = "Chamfer_Test"
            Set Feature = Extra
        Case "shell"
            Set Pad = Base(doc)
            Set Extra = doc.Part.ShapeFactory.AddNewShell(doc.Part.CreateReferenceFromBRepName("RSur:(Face:(Brp:(Pad_Block;2);None:();Cf11:());WithTemporaryBody;WithoutBuildError;WithSelectingFeatureSupport;MFBRepVersion_CXR15)", Pad), 2.0, 0.0)
            Extra.Name = "Shell_Test"
            Set Feature = Extra
        Case "sketch_cst"
            Set Pad = Constrained(doc)
            Set Feature = Pad
        Case "formula"
            Set Pad = Base(doc)
            Set Param = doc.Part.Parameters.CreateDimension("Height", "LENGTH", 20.0)
            Set Extra = doc.Part.Relations.CreateFormula("Formula_Height", "", Pad.FirstLimit.Dimension, "Height")
            Set Feature = Pad
        Case Else
            Halt "unknown_specimen"
    End Select
End Sub

' Change one dimension of the part. No Update follows here.
Sub Edit(id, doc)
    Select Case id
        Case "pad_len"
            Pad.FirstLimit.Dimension.Value = 25.0
        Case "pad_second"
            Pad.SecondLimit.Dimension.Value = 8.0
        Case "pad_sym"
            Pad.FirstLimit.Dimension.Value = 25.0
        Case "twin_pad"
            Pad.FirstLimit.Dimension.Value = 20.0
        Case "pocket_depth"
            Pocket.FirstLimit.Dimension.Value = 12.0
        Case "pocket_through"
            Pocket.FirstLimit.LimitMode = 2
        Case "circle_radius"
            RadiusConstraint(doc).Dimension.Value = RadiusConstraint(doc).Dimension.Value * 1.2
        Case "plate_big"
            Pocket.Sketch.Constraints.Item(1).Dimension.Value = Pocket.Sketch.Constraints.Item(1).Dimension.Value * 1.2
        Case "hole_blind"
            Hole.Diameter.Value = 12.0
        Case "hole_depth"
            Hole.BottomLimit.Dimension.Value = 14.0
        Case "hole_v"
            Hole.Diameter.Value = 12.0
        Case "hole_through"
            Hole.Diameter.Value = 12.0
        Case "hole_cbore"
            Hole.HeadDepth.Value = 7.0
        Case "hole_csink"
            Hole.HeadDepth.Value = 4.0
        Case "hole_cdrill"
            Hole.HeadDepth.Value = 7.0
        Case "hole_taper"
            Hole.Diameter.Value = 12.0
        Case "hole_thread"
            Hole.ThreadDepth.Value = 9.0
        Case "hole_moved"
            Hole.SetOrigin 20.0, 10.0, 0.0
        Case "shaft"
            Extra.FirstAngle.Value = 270.0
        Case "pattern_rect"
            Extra.FirstDirectionRepartition.InstancesCount.Value = 4
        Case "mirror"
            Pad.FirstLimit.Dimension.Value = 25.0
        Case "boolean_add"
            ToolPad.FirstLimit.Dimension.Value = 35.0
        Case "boolean_remove"
            ToolPad.FirstLimit.Dimension.Value = 15.0
        Case "fillet"
            Extra.Radius.Value = 4.0
        Case "chamfer"
            Extra.Length1.Value = 3.0
        Case "shell"
            Extra.InternalThickness.Value = 3.0
        Case "sketch_cst"
            Param.Dimension.Value = 110.0
        Case "formula"
            Param.Value = 25.0
        Case Else
            Halt "unknown_specimen"
    End Select
End Sub

' A rectangle on the plane XY from x1, y1 to x2, y2, padded by height.
Function Slab(doc, x1, y1, x2, y2, height, tag)
    Dim part, sketch, factory, made
    Set part = doc.Part
    Set sketch = part.MainBody.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_" & tag
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    factory.CreateLine x1, y1, x2, y1
    factory.CreateLine x2, y1, x2, y2
    factory.CreateLine x2, y2, x1, y2
    factory.CreateLine x1, y2, x1, y1
    sketch.CloseEdition
    part.InWorkObject = part.MainBody
    part.Update
    Set made = part.ShapeFactory.AddNewPad(sketch, height)
    made.Name = "Pad_" & tag
    part.Update
    Set Slab = made
End Function

' The block of most specimens: 100 x 60 x 20 mm, centred on the origin.
Function Base(doc)
    Set Base = Slab(doc, -50.0, -30.0, 50.0, 30.0, 20.0, "Block")
End Function

' The design of the first run with other numbers. hx and hy are half the sides.
Function Plate(doc, hx, hy, height, radius, depth)
    Dim part, sketch, factory, circle, constraint, made
    Set part = doc.Part
    Set Pad = Slab(doc, -hx, -hy, hx, hy, height, "Block")
    Set sketch = part.MainBody.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_Circle"
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    Set circle = factory.CreateClosedCircle(0.0, 0.0, radius)
    circle.CenterPoint = sketch.AbsoluteAxis.Origin
    Set constraint = sketch.Constraints.AddMonoEltCst(14, part.CreateReferenceFromObject(circle))
    constraint.Mode = 0
    sketch.CloseEdition
    part.InWorkObject = part.MainBody
    part.Update
    Set made = part.ShapeFactory.AddNewPocket(sketch, depth)
    made.Name = "Pocket_Circle"
    If Direction >= 0 Then made.DirectionOrientation = Direction
    part.Update
    Set Plate = made
End Function

' A blind Hole from the plane XY at x, y. If it removes nothing it is reversed.
Function NewHole(doc, x, y, depth)
    Dim part, before, made
    Set part = doc.Part
    before = SolidVolume(doc)
    Set made = part.ShapeFactory.AddNewHoleFromPoint(x, y, 0.0, _
        part.CreateReferenceFromObject(part.OriginElements.PlaneXY), depth)
    made.Name = "Hole_Test"
    made.Type = 0
    made.BottomType = 0
    made.Diameter.Value = 10.0
    part.Update
    If before - SolidVolume(doc) < before * 0.000001 Then
        made.Reverse
        part.Update
        Note CurrentId & ".hole_reversed", "true"
    End If
    Set NewHole = made
End Function

' A profile from x 10 to 30 and y 0 to 20, turned about the vertical axis of the sketch.
Function Ring(doc)
    Dim part, sketch, factory, made
    Set part = doc.Part
    Set sketch = part.MainBody.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_Ring"
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    factory.CreateLine 10.0, 0.0, 30.0, 0.0
    factory.CreateLine 30.0, 0.0, 30.0, 20.0
    factory.CreateLine 30.0, 20.0, 10.0, 20.0
    factory.CreateLine 10.0, 20.0, 10.0, 0.0
    sketch.CenterLine = factory.CreateLine(0.0, 0.0, 0.0, 40.0)
    sketch.CloseEdition
    part.InWorkObject = part.MainBody
    part.Update
    Set made = part.ShapeFactory.AddNewShaft(sketch)
    made.Name = "Shaft_Test"
    part.Update
    Set Ring = made
End Function

' A second body with a block of 40 x 40 mm of the given height. The main body stays current.
Function SecondBody(doc, height)
    Dim part, sketch, factory, made
    Set part = doc.Part
    Set made = part.Bodies.Add()
    made.Name = "Body_Tool"
    Set sketch = made.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_Tool"
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    factory.CreateLine -20.0, -20.0, 20.0, -20.0
    factory.CreateLine 20.0, -20.0, 20.0, 20.0
    factory.CreateLine 20.0, 20.0, -20.0, 20.0
    factory.CreateLine -20.0, 20.0, -20.0, -20.0
    sketch.CloseEdition
    part.InWorkObject = made
    part.Update
    Set ToolPad = part.ShapeFactory.AddNewPad(sketch, height)
    ToolPad.Name = "Pad_Tool"
    part.InWorkObject = part.MainBody
    part.Update
    Set SecondBody = made
End Function

' The block from a sketch with a length, a distance, two directions and a right angle.
' Param becomes the length constraint of the lower side.
Function Constrained(doc)
    Dim part, sketch, factory, a, b, c, d, cs, made
    Set part = doc.Part
    Set sketch = part.MainBody.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_Block"
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    Set a = factory.CreateLine(-50.0, -30.0, 50.0, -30.0)
    Set b = factory.CreateLine(50.0, -30.0, 50.0, 30.0)
    Set c = factory.CreateLine(50.0, 30.0, -50.0, 30.0)
    Set d = factory.CreateLine(-50.0, 30.0, -50.0, -30.0)
    Set cs = sketch.Constraints
    cs.AddMonoEltCst 10, part.CreateReferenceFromObject(a)
    cs.AddMonoEltCst 13, part.CreateReferenceFromObject(b)
    cs.AddBiEltCst 11, part.CreateReferenceFromObject(b), part.CreateReferenceFromObject(c)
    cs.AddBiEltCst 1, part.CreateReferenceFromObject(a), part.CreateReferenceFromObject(c)
    Set Param = cs.AddMonoEltCst(5, part.CreateReferenceFromObject(a))
    sketch.CloseEdition
    part.InWorkObject = part.MainBody
    part.Update
    Set made = part.ShapeFactory.AddNewPad(sketch, 20.0)
    made.Name = "Pad_Block"
    part.Update
    Set Constrained = made
End Function

' bound is True for the twin: the centre sits on the sketch origin and a driving
' radius is added. It is False for the free circle of the staged control.
Function BuildPlate(doc, direction, label, bound)
    Dim part, body, sketch, factory, circle, radius, pad, pocket, block
    Set part = doc.Part
    Set body = part.MainBody

    Stage = label & ".sketch_block"
    Set sketch = body.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_Block"
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    factory.CreateLine -70.0, -40.0, 70.0, -40.0
    factory.CreateLine 70.0, -40.0, 70.0, 40.0
    factory.CreateLine 70.0, 40.0, -70.0, 40.0
    factory.CreateLine -70.0, 40.0, -70.0, -40.0
    sketch.CloseEdition
    part.InWorkObject = body
    part.Update

    Stage = label & ".pad"
    Set pad = part.ShapeFactory.AddNewPad(sketch, 16.0)
    pad.Name = "Pad_Block"
    part.Update
    block = SolidVolume(doc)

    Stage = label & ".sketch_circle"
    Set sketch = body.Sketches.Add(part.OriginElements.PlaneXY)
    sketch.Name = "Sketch_Circle"
    part.InWorkObject = sketch
    Set factory = sketch.OpenEdition()
    Set circle = factory.CreateClosedCircle(0.0, 0.0, 15.0)
    If bound Then
        circle.CenterPoint = sketch.AbsoluteAxis.Origin
        Set radius = sketch.Constraints.AddMonoEltCst(14, part.CreateReferenceFromObject(circle))
        radius.Mode = 0
    End If
    sketch.CloseEdition
    part.InWorkObject = body
    part.Update

    Stage = label & ".pocket"
    Set pocket = part.ShapeFactory.AddNewPocket(sketch, 10.0)
    pocket.Name = "Pocket_Circle"
    If direction >= 0 Then pocket.DirectionOrientation = direction
    Stage = label & ".pocket_update"
    part.Update
    BuildPlate = 1 - SolidVolume(doc) / block
End Function

Function RadiusConstraint(doc)
    Dim cs
    Set cs = doc.Part.MainBody.Shapes.Item("Pocket_Circle").Sketch.Constraints
    If cs.Count <> 1 Then Halt "radius_missing_or_ambiguous"
    If cs.Item(1).Type <> 14 Then Halt "radius_missing_or_ambiguous"
    Set RadiusConstraint = cs.Item(1)
End Function

Function Exists(path)
    Exists = 0
    If Fso.FileExists(path) Then Exists = 1
End Function

Function Text()
    Dim stream
    Text = ""
    If Not Fso.FileExists(ReportPath) Then Exit Function
    Set stream = Fso.OpenTextFile(ReportPath, 1)
    If Not stream.AtEndOfStream Then Text = stream.ReadAll
    stream.Close
End Function

Function Done(mark)
    Done = (InStr(Chr(10) & Text(), Chr(10) & mark) > 0)
End Function

Function Sessions()
    Sessions = UBound(Split(Text(), ".session=begin"))
    If Sessions < 0 Then Sessions = 0
End Function

Function Size(part, shapes)
    On Error Resume Next
    Err.Clear
    Size = "unreadable"
    If shapes Then
        Size = Num(part.MainBody.Shapes.Count)
    Else
        Size = Num(part.MainBody.Sketches.Count)
    End If
    Err.Clear
End Function

Function Has(part, name)
    Dim found
    On Error Resume Next
    Err.Clear
    Has = False
    Set found = part.MainBody.Shapes.Item(name)
    If Err.Number = 0 Then Has = True
    Err.Clear
End Function

' Volume of the main body. Space Analysis first. Without it the product
' analysis is used for every reading, so ratios stay within one source.
Function SolidVolume(doc)
    Dim found
    found = -1
    If VolumeSource <> "analyze" Then
        found = SpaVolume(doc)
        If found >= 0 Then VolumeSource = "spa"
    End If
    If VolumeSource <> "spa" Then
        found = AnalyzeVolume(doc)
        If found >= 0 Then VolumeSource = "analyze"
    End If
    If found < 0 Then Err.Raise 51
    SolidVolume = found
End Function

Function SpaVolume(doc)
    Dim spa, reference
    On Error Resume Next
    Err.Clear
    SpaVolume = -1
    Set spa = doc.GetWorkbench("SPAWorkbench")
    Set reference = doc.Part.CreateReferenceFromObject(doc.Part.MainBody)
    SpaVolume = spa.GetMeasurable(reference).Volume
    If Err.Number <> 0 Then SpaVolume = -1
    Err.Clear
End Function

Function AnalyzeVolume(doc)
    On Error Resume Next
    Err.Clear
    AnalyzeVolume = -1
    AnalyzeVolume = doc.Product.Analyze.Volume
    If Err.Number <> 0 Then AnalyzeVolume = -1
    Err.Clear
End Function

' A reading that fails is written as unreadable. It never stops the run.
Sub Snapshot(label, doc)
    Dim part, pad, pocket, sketch, radius, value
    On Error Resume Next
    Err.Clear
    Set part = doc.Part
    Set pad = part.MainBody.Shapes.Item("Pad_Block")
    Set pocket = part.MainBody.Shapes.Item("Pocket_Circle")
    Set sketch = pocket.Sketch
    Set radius = sketch.Constraints.Item(1)
    value = "unreadable"
    value = Num(sketch.Constraints.Count)
    Note label & ".constraints", value
    value = "unreadable"
    value = Num(radius.Type)
    Note label & ".constraint_type", value
    value = "unreadable"
    value = Num(radius.Mode)
    Note label & ".constraint_mode", value
    value = "unreadable"
    value = Num(radius.Status)
    Note label & ".constraint_status", value
    value = "unreadable"
    value = Num(radius.Dimension.Value)
    Note label & ".dimension", value
    value = "unreadable"
    value = Num(CircleRadius(sketch))
    Note label & ".circle_radius", value
    value = "unreadable"
    value = Num(pad.FirstLimit.Dimension.Value)
    Note label & ".pad_height", value
    value = "unreadable"
    value = Num(pocket.FirstLimit.Dimension.Value)
    Note label & ".pocket_depth", value
    value = "unreadable"
    value = Flag(part.IsUpToDate(sketch))
    Note label & ".sketch_up_to_date", value
    value = "unreadable"
    value = Flag(part.IsUpToDate(pad))
    Note label & ".pad_up_to_date", value
    value = "unreadable"
    value = Flag(part.IsUpToDate(pocket))
    Note label & ".pocket_up_to_date", value
    value = "unreadable"
    value = Flag(part.IsInactive(pad))
    Note label & ".pad_inactive", value
    value = "unreadable"
    value = Flag(part.IsInactive(pocket))
    Note label & ".pocket_inactive", value
    Measure label, doc
    Err.Clear
End Sub

Sub Measure(label, doc)
    Dim spa, reference, volume, cog(2)
    On Error Resume Next
    Err.Clear
    volume = SolidVolume(doc)
    If Err.Number <> 0 Then
        Note label & ".volume", "unmeasurable"
    Else
        Note label & ".volume", Num(volume)
        Set spa = doc.GetWorkbench("SPAWorkbench")
        Set reference = doc.Part.CreateReferenceFromObject(doc.Part.MainBody)
        spa.GetMeasurable(reference).GetCOG cog
        If Err.Number <> 0 Then
            Note label & ".cog", "unmeasurable"
        Else
            Note label & ".cog", Num(cog(0)) & " " & Num(cog(1)) & " " & Num(cog(2))
        End If
    End If
    Err.Clear
End Sub

' The circle is found by its Radius property. Element names depend on the language.
Function CircleOf(sketch)
    Dim i, found, element
    Set CircleOf = Nothing
    On Error Resume Next
    Err.Clear
    For i = 1 To sketch.GeometricElements.Count
        found = -1
        Set element = sketch.GeometricElements.Item(i)
        found = element.Radius
        If found > 0 Then Set CircleOf = element
    Next
    Err.Clear
End Function

Function CircleRadius(sketch)
    Dim circle
    CircleRadius = -1
    Set circle = CircleOf(sketch)
    If Not circle Is Nothing Then CircleRadius = circle.Radius
End Function

' Each line is written and closed at once. A crash keeps what was written.
Sub Note(key, value)
    Dim stream
    Set stream = Fso.OpenTextFile(ReportPath, 8, True)
    stream.WriteLine key & "=" & value
    stream.Close
End Sub

' CStr follows the regional settings. The report always uses a decimal point.
Function Num(value)
    Num = Replace(CStr(value), ",", ".")
End Function

Function Flag(value)
    If value Then
        Flag = "true"
    Else
        Flag = "false"
    End If
End Function

' A message of CATIA without line breaks and without the folder.
Function Clean(text)
    Clean = Replace(Replace(CStr(text), Chr(13), " "), Chr(10), " ")
    If Folder <> "" Then Clean = Replace(Clean, Folder, "(folder)")
End Function

Sub Halt(code)
    Reason = code
    Err.Raise 51
End Sub

CATMain
