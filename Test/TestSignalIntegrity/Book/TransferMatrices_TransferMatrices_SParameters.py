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
    def SParameters(self):
        if self.Inputs == self.Outputs:
            return SParameters(self.f,self)
        else:
            squareMatrices=[]
            P=max(self.Inputs,self.Outputs)
            for transferMatrix in self:
                squareMatrix=zeros((P,P),complex).tolist()
                for r in range(len(transferMatrix)):
                    for c in range(len(transferMatrix[0])):
                        squareMatrix[r][c]=transferMatrix[r][c]
                squareMatrices.append(squareMatrix)
            return SParameters(self.f,squareMatrices)
...
