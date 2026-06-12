#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Simulation MCP Flowgraph
# Author: gnuradio-mcp-server
# Copyright: None
# Description: No-hardware simulation for CI/offline testing. Two test tones at +10 kHz and +50 kHz offset from center.
# GNU Radio version: 3.10.12.0

from PyQt5 import Qt
from gnuradio import qtgui
from gnuradio import analog
from gnuradio import blocks
from gnuradio import zeromq
from xmlrpc.server import SimpleXMLRPCServer
import threading
import sip
from gnuradio import gr
from gnuradio.filter import firdes
from gnuradio.fft import window
import sys
import signal
from argparse import ArgumentParser
from gnuradio.eng_arg import eng_float, intx
from gnuradio import eng_notation




class simulation_mcp(gr.top_block, Qt.QWidget):

    def __init__(self):
        gr.top_block.__init__(self, "Simulation MCP Flowgraph", catch_exceptions=True)
        Qt.QWidget.__init__(self)
        self.setWindowTitle("Simulation MCP Flowgraph")
        qtgui.util.check_set_qss()
        try:
            self.setWindowIcon(Qt.QIcon.fromTheme('gnuradio-grc'))
        except BaseException as exc:
            print(f"Qt GUI: Could not set Icon: {str(exc)}", file=sys.stderr)
        self.top_scroll_layout = Qt.QVBoxLayout()
        self.setLayout(self.top_scroll_layout)
        self.top_scroll = Qt.QScrollArea()
        self.top_scroll.setFrameStyle(Qt.QFrame.NoFrame)
        self.top_scroll_layout.addWidget(self.top_scroll)
        self.top_scroll.setWidgetResizable(True)
        self.top_widget = Qt.QWidget()
        self.top_scroll.setWidget(self.top_widget)
        self.top_layout = Qt.QVBoxLayout(self.top_widget)
        self.top_grid_layout = Qt.QGridLayout()
        self.top_layout.addLayout(self.top_grid_layout)

        self.settings = Qt.QSettings("gnuradio/flowgraphs", "simulation_mcp")

        try:
            geometry = self.settings.value("geometry")
            if geometry:
                self.restoreGeometry(geometry)
        except BaseException as exc:
            print(f"Qt GUI: Could not restore geometry: {str(exc)}", file=sys.stderr)
        self.flowgraph_started = threading.Event()

        ##################################################
        # Variables
        ##################################################
        self.samp_rate = samp_rate = 2e6
        self.gain = gain = 30
        self.freq = freq = 100e6

        ##################################################
        # Blocks
        ##################################################

        self.zmq_pub_sink_0 = zeromq.pub_sink(gr.sizeof_gr_complex, 1, 'tcp://127.0.0.1:5555', 100, False, (-1), '', True, True)
        self.xmlrpc_server_0 = SimpleXMLRPCServer(('127.0.0.1', 8080), allow_none=True)
        self.xmlrpc_server_0.register_instance(self)
        self.xmlrpc_server_0.register_introspection_functions()
        self.xmlrpc_server_0_thread = threading.Thread(target=self.xmlrpc_server_0.serve_forever)
        self.xmlrpc_server_0_thread.daemon = True
        self.xmlrpc_server_0_thread.start()
        self.throttle_0 = blocks.throttle(gr.sizeof_gr_complex*1, samp_rate,True)
        self.sig_source_50k = analog.sig_source_c(samp_rate, analog.GR_COS_WAVE, 50e3, 0.3, 0, 0)
        self.sig_source_10k = analog.sig_source_c(samp_rate, analog.GR_COS_WAVE, 10e3, 0.5, 0, 0)
        self.freq_sink_0 = qtgui.freq_sink_c(
            1024, #size
            window.WIN_BLACKMAN_hARRIS, #wintype
            freq, #fc
            samp_rate, #bw
            'Spectrum', #name
            1,
            None # parent
        )
        self.freq_sink_0.set_update_time(0.10)
        self.freq_sink_0.set_y_axis((-140), 10)
        self.freq_sink_0.set_y_label('Relative Gain', 'dB')
        self.freq_sink_0.set_trigger_mode(qtgui.TRIG_MODE_FREE, 0.0, 0, "")
        self.freq_sink_0.enable_autoscale(False)
        self.freq_sink_0.enable_grid(False)
        self.freq_sink_0.set_fft_average(1.0)
        self.freq_sink_0.enable_axis_labels(True)
        self.freq_sink_0.enable_control_panel(False)
        self.freq_sink_0.set_fft_window_normalized(False)



        labels = ['', '', '', '', '',
            '', '', '', '', '']
        widths = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        colors = ["blue", "red", "green", "black", "cyan",
            "magenta", "yellow", "dark red", "dark green", "dark blue"]
        alphas = [1.0, 1.0, 1.0, 1.0, 1.0,
            1.0, 1.0, 1.0, 1.0, 1.0]

        for i in range(1):
            if len(labels[i]) == 0:
                self.freq_sink_0.set_line_label(i, "Data {0}".format(i))
            else:
                self.freq_sink_0.set_line_label(i, labels[i])
            self.freq_sink_0.set_line_width(i, widths[i])
            self.freq_sink_0.set_line_color(i, colors[i])
            self.freq_sink_0.set_line_alpha(i, alphas[i])

        self._freq_sink_0_win = sip.wrapinstance(self.freq_sink_0.qwidget(), Qt.QWidget)
        self.top_layout.addWidget(self._freq_sink_0_win)
        self.add_0 = blocks.add_vcc(1)


        ##################################################
        # Connections
        ##################################################
        self.connect((self.add_0, 0), (self.throttle_0, 0))
        self.connect((self.sig_source_10k, 0), (self.add_0, 0))
        self.connect((self.sig_source_50k, 0), (self.add_0, 1))
        self.connect((self.throttle_0, 0), (self.freq_sink_0, 0))
        self.connect((self.throttle_0, 0), (self.zmq_pub_sink_0, 0))


    def closeEvent(self, event):
        self.settings = Qt.QSettings("gnuradio/flowgraphs", "simulation_mcp")
        self.settings.setValue("geometry", self.saveGeometry())
        self.stop()
        self.wait()

        event.accept()

    def get_samp_rate(self):
        return self.samp_rate

    def set_samp_rate(self, samp_rate):
        self.samp_rate = samp_rate
        self.sig_source_10k.set_sampling_freq(self.samp_rate)
        self.sig_source_50k.set_sampling_freq(self.samp_rate)
        self.throttle_0.set_sample_rate(self.samp_rate)
        self.freq_sink_0.set_frequency_range(self.freq, self.samp_rate)

    def get_gain(self):
        return self.gain

    def set_gain(self, gain):
        self.gain = gain

    def get_freq(self):
        return self.freq

    def set_freq(self, freq):
        self.freq = freq
        self.freq_sink_0.set_frequency_range(self.freq, self.samp_rate)




def main(top_block_cls=simulation_mcp, options=None):

    qapp = Qt.QApplication(sys.argv)

    tb = top_block_cls()

    tb.start()
    tb.flowgraph_started.set()

    tb.show()

    def sig_handler(sig=None, frame=None):
        tb.stop()
        tb.wait()

        Qt.QApplication.quit()

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    timer = Qt.QTimer()
    timer.start(500)
    timer.timeout.connect(lambda: None)

    qapp.exec_()

if __name__ == '__main__':
    main()
