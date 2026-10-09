class TransferMatrices(CallBacker):
    def __init__(self,f,d,inputs=0):
        self.f=FrequencyList(f)
        self.values=np.asarray(d,dtype=complex)
        CallBacker.__init__(self)
        self.Inputs=len(d[0][0]) if len(d[0]) else inputs
        self.Outputs=len(d[0])
        self.fr=None
        self.ir=None
        self.td=None
        self._irTimeBeforeZero=None
...
    def FrequencyResponse(self,o,i):
        if not self.cacheResponses or self.fr == None:
            return FrequencyResponse(self.f,[Matrix[o-1][i-1]
                                             for Matrix in self])
        else:
            return copy.deepcopy(self.fr[o-1][i-1])
    def FrequencyResponses(self):
        fr=self._FrequencyResponses()
        return copy.deepcopy(fr) if self.cacheResponses and fr is not None else fr
...
    def ImpulseResponses(self,td=None,time_before_0=None):
        ir=self._ImpulseResponses(td,time_before_0)
        return copy.deepcopy(ir) if self.cacheResponses and ir is not None else ir
...
    def Resample(self,fdp):
        fr = self.FrequencyResponses()
        fr = [[fr[o][s].Resample(fdp)
            for s in range(self.Inputs)]
               for o in range(self.Outputs)]
        d = [[[fr[o][s][n]
               for s in range(self.Inputs)]
                    for o in range(self.Outputs)]
                        for n in range(len(fdp))]
        return TransferMatrices(fdp,d)
...
