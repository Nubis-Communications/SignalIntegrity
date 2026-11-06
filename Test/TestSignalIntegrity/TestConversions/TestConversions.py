"""
TestConversions.py
"""

# Copyright (c) 2018-2020 Teledyne LeCroy, Inc.
# Copyright (c) 2021-2025 Nubis Communications, Inc.
# Copyright (c) 2026 Ciena, Inc.
# All rights reserved worldwide.
#
# This file is part of SignalIntegrity.
#
# SignalIntegrity is free software: You can redistribute it and/or modify it under the terms
# of the GNU General Public License as published by the Free Software Foundation, either
# version 3 of the License, or any later version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;
# without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
# See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along with this program.
# If not, see <https://www.gnu.org/licenses/>
import unittest
import os

import SignalIntegrity.Lib as si
from numpy import linalg
from numpy import array
from numpy import sqrt
import numpy as np

class TestConversions(unittest.TestCase,si.test.RoutineWriterTesterHelper):
    def __init__(self, methodName='runTest'):
        unittest.TestCase.__init__(self,methodName)
        si.test.RoutineWriterTesterHelper.__init__(self)
    def setUp(self):
        self.cwd=os.getcwd()
        os.chdir(os.path.dirname(os.path.realpath(__file__)))
    def tearDown(self):
        os.chdir(self.cwd)
    def testGeneralizedTransferParameters(self):
        systems=[
            ([[0.1,0.7],[0.6,-0.2]],None,None),
            ([[0.1,0.02,0.7,0.04],[0.03,0.15,0.06,0.65],
              [0.6,0.05,0.12,0.02],[0.04,0.55,0.01,0.08]],None,None),
            ([[0.1,0.02,0.7,0.04],[0.03,0.15,0.06,0.65],
              [0.6,0.05,0.12,0.02],[0.04,0.55,0.01,0.08]],[2,4],[3,1])]
        for scattering,left,right in systems:
            with self.subTest(left=left,right=right,ports=len(scattering)):
                transfer=si.cvt.S2T(scattering,left,right)
                incident=array([complex(p+1,0.2*p) for p in range(len(scattering))])
                reflected=array(scattering).dot(incident)
                lp=list(range(1,len(scattering)//2+1)) if left is None else left
                rp=list(range(len(scattering)//2+1,len(scattering)+1)) if right is None else right
                leftWaves=[wave for p in lp for wave in (reflected[p-1],incident[p-1])]
                rightWaves=[wave for p in rp for wave in (incident[p-1],reflected[p-1])]
                np.testing.assert_allclose(array(transfer).dot(rightWaves),leftWaves,
                                           rtol=1e-12,atol=1e-12)
                np.testing.assert_allclose(si.cvt.T2S(transfer,left,right),scattering,
                                           rtol=1e-12,atol=1e-12)

    def testReferenceImpedancePreservesNetwork(self):
        impedance=[[80.+10j,12.-3j],[7.+2j,120.-15j]]
        cases=[
            (75.,None,None,None),
            ([25.+5j,75.-3j],[50.,60.],[2.+1j,3.-0.5j],[4.-0.2j,5.+0.1j]),
            (np.diag([25.+5j,75.-3j]),np.diag([50.,60.]),
             np.diag([2.+1j,3.-0.5j]),np.diag([4.-0.2j,5.+0.1j])),
            (50.,50.,2.,3.)]
        for final,initial,finalScaling,initialScaling in cases:
            with self.subTest(final=final,initial=initial):
                scattering=si.cvt.Z2S(impedance,initial,initialScaling)
                actual=si.cvt.ReferenceImpedance(scattering,final,initial,
                                                  finalScaling,initialScaling)
                expected=si.cvt.Z2S(impedance,final,finalScaling)
                np.testing.assert_allclose(actual,expected,rtol=1e-12,atol=1e-12)
                restored=si.cvt.ReferenceImpedance(actual,initial,final,
                                                    initialScaling,finalScaling)
                np.testing.assert_allclose(restored,scattering,rtol=1e-12,atol=1e-12)

    def testReferenceImpedanceEquivalentSpecifications(self):
        scattering=[[0.1,0.7],[0.6,-0.2]]
        for final,initial in [(50.,50.),(50.,None),
                              (np.diag([50.,75.]),np.diag([50.,75.]))]:
            with self.subTest(final=final,initial=initial):
                self.assertIs(si.cvt.ReferenceImpedance(scattering,final,initial),scattering)

    def testNormalizationScalarListAndMatrixForms(self):
        impedances=[25.+4j,75.-2j]
        scaling=[2.+1j,3.-0.5j]
        for z0,k,expectedZ0,expectedK in [
                (25.+4j,2.+1j,np.diag([25.+4j]*2),np.diag([2.+1j]*2)),
                (impedances,scaling,np.diag(impedances),np.diag(scaling)),
                (np.diag(impedances),np.diag(scaling),np.diag(impedances),np.diag(scaling))]:
            with self.subTest(z0=z0,k=k):
                actualZ0,actualK=si.cvt.Z0KHelper((z0,k),2)
                np.testing.assert_array_equal(actualZ0,expectedZ0)
                np.testing.assert_array_equal(actualK,expectedK)
        z0,k=si.cvt.Z0KHelperPW(np.diag([-25.+4j,100.-2j]),2)
        np.testing.assert_array_equal(z0,np.diag([-25.+4j,100.-2j]))
        np.testing.assert_array_equal(k,np.diag([5.,10.]))

    def testConversionsRejectNaNResults(self):
        invalid=[[np.nan,0.7],[0.6,0.1]]
        converters=[si.cvt.ABCD2S,si.cvt.S2ABCD,si.cvt.S2Y,si.cvt.S2Z,
                    si.cvt.Y2S,si.cvt.Sp2Sw,si.cvt.Sw2Sp,si.cvt.S2T,si.cvt.T2S]
        for convert in converters:
            with self.subTest(conversion=convert.__name__):
                with np.errstate(invalid='ignore'),self.assertRaises(linalg.LinAlgError):
                    convert(invalid)
        with np.errstate(invalid='ignore'),self.assertRaises(linalg.LinAlgError):
            si.cvt.ReferenceImpedance(invalid,75.)

    def testABCD2SDefault(self):
        R=100
        ABCD=[[1,-R],[0,1]]
        difference = linalg.norm(si.dev.SeriesZ(R)-array(si.cvt.ABCD2S(ABCD)))
        self.assertTrue(difference<1e-10,'100 ohm ABCD not equal S with default Z0, K')
    def testS2ABCDDefault(self):
        R=100
        ABCD=[[1,-R],[0,1]]
        difference = linalg.norm(si.cvt.S2ABCD(si.dev.SeriesZ(R))-array(ABCD))
        self.assertTrue(difference<1e-10,'100 ohm ABCD not equal S with default Z0, K')
    def testABCD2S50(self):
        R=20
        ABCD=[[1,-R],[0,1]]
        Z0=50.0
        difference = linalg.norm(si.dev.SeriesZ(R,Z0)-array(si.cvt.ABCD2S(ABCD,Z0)))
        self.assertTrue(difference<1e-10,'20 ohm ABCD not equal S with  Z0=50 ohm, default K')
    def testS2ABCD50(self):
        R=20
        ABCD=[[1,-R],[0,1]]
        Z0=50.0
        difference = linalg.norm(si.cvt.S2ABCD(si.dev.SeriesZ(R,Z0),Z0)-array(ABCD))
        self.assertTrue(difference<1e-10,'20 ohm ABCD not equal S with  Z0=50 ohm, default K')
    def testABCD2S150(self):
        R=85
        ABCD=[[1,-R],[0,1]]
        Z0=100.0
        difference = linalg.norm(si.dev.SeriesZ(R,Z0)-array(si.cvt.ABCD2S(ABCD,Z0)))
        self.assertTrue(difference<1e-10,'85 ohm ABCD not equal S with  Z0=150 ohm, default K')
    def testS2ABCD150(self):
        R=85
        ABCD=[[1,-R],[0,1]]
        Z0=100.0
        difference = linalg.norm(si.cvt.S2ABCD(si.dev.SeriesZ(R,Z0),Z0)-array(ABCD))
        self.assertTrue(difference<1e-10,'85 ohm ABCD not equal S with  Z0=150 ohm, default K')
    def testABCD2SZ0ListConstant(self):
        R=29
        ABCD=[[1,-R],[0,1]]
        Z0=[45.,45.]
        difference = linalg.norm(si.dev.SeriesZZ0K(R,Z0)-array(si.cvt.ABCD2S(ABCD,Z0)))
        self.assertTrue(difference<1e-10,'29 ohm ABCD not equal S with  Z0=list same, default K')
    def testS2ABCDZ0ListConstant(self):
        R=29
        ABCD=[[1,-R],[0,1]]
        Z0=[45.,45.]
        difference = linalg.norm(si.cvt.S2ABCD(si.dev.SeriesZZ0K(R,Z0),Z0)-array(ABCD))
        self.assertTrue(difference<1e-10,'29 ohm ABCD not equal S with  Z0=list same, default K')
    def testABCD2SZ0ListDifferent(self):
        R=134
        ABCD=[[1,-R],[0,1]]
        Z0=[25.,95.]
        difference = linalg.norm(si.dev.SeriesZZ0K(R,Z0)-array(si.cvt.ABCD2S(ABCD,Z0)))
        self.assertTrue(difference<1e-10,'134 ohm ABCD not equal S with  Z0=list different, default K')
    def testS2ABCDZ0ListDifferent(self):
        R=134
        ABCD=[[1,-R],[0,1]]
        Z0=[25.,95.]
        difference = linalg.norm(si.cvt.S2ABCD(si.dev.SeriesZZ0K(R,Z0),Z0)-array(ABCD))
        self.assertTrue(difference<1e-10,'134 ohm ABCD not equal S with  Z0=list different, default K')
    def testABCD2SComplexZ(self):
        R=23+1j*134
        ABCD=[[1,-R],[0,1]]
        Z0=[25.,95.]
        difference = linalg.norm(si.dev.SeriesZZ0K(R,Z0)-array(si.cvt.ABCD2S(ABCD,Z0)))
        self.assertTrue(difference<1e-10,'Complex Series Z ABCD not equal S with  Z0=list different, default K')
    def testS2ABCDComplexZ(self):
        R=23+1j*134
        ABCD=[[1,-R],[0,1]]
        Z0=[25.,95.]
        difference = linalg.norm(si.cvt.S2ABCD(si.dev.SeriesZZ0K(R,Z0),Z0)-array(ABCD))
        self.assertTrue(difference<1e-10,'Complex Series Z ABCD not equal S with  Z0=list different, default K')
    def testABCD2SComplexZComplexZ0List(self):
        R=23+1j*134
        ABCD=[[1,-R],[0,1]]
        Z0=[25+1j*34,95.-1j*91]
        difference = linalg.norm(si.dev.SeriesZZ0K(R,Z0)-array(si.cvt.ABCD2S(ABCD,Z0)))
        self.assertTrue(difference<0.0001,'Complex Series Z ABCD not equal S with  Z0=list different, default K')
    def testS2ABCDComplexZComplexZ0List(self):
        R=23+1j*134
        ABCD=[[1,-R],[0,1]]
        Z0=[25+1j*34,95.-1j*91]
        difference = linalg.norm(si.cvt.S2ABCD(si.dev.SeriesZZ0K(R,Z0),Z0)-array(ABCD))
        self.assertTrue(difference<0.0001,'Complex Series Z ABCD not equal S with  Z0=list different, default K')
    def testABCD2SComplexZComplexZ0array(self):
        R=23+1j*134
        ABCD=[[1,-R],[0,1]]
        Z0=array([[25+1j*34,0.0],[0.0,95.-1j*91]])
        difference = linalg.norm(si.dev.SeriesZZ0K(R,Z0)-array(si.cvt.ABCD2S(ABCD,Z0)))
        self.assertTrue(difference<1e-10,'Complex Series Z ABCD not equal S with  Z0=list different, default K')
    def testS2ABCDComplexZComplexZ0array(self):
        R=23+1j*134
        ABCD=[[1,-R],[0,1]]
        Z0=array([[25+1j*34,0.0],[0.0,95.-1j*91]])
        difference = linalg.norm(si.cvt.S2ABCD(si.dev.SeriesZZ0K(R,Z0),Z0)-array(ABCD))
        self.assertTrue(difference<1e-10,'Complex Series Z ABCD not equal S with  Z0=list different, default K')
    def testABCD2SComplexZComplexZ0matrix(self):
        R=23+1j*134
        ABCD=[[1,-R],[0,1]]
        Z0=array([[25+1j*34,0.0],[0.0,95.-1j*91]])
        difference = linalg.norm(si.dev.SeriesZZ0K(R,Z0)-array(si.cvt.ABCD2S(ABCD,Z0)))
        self.assertTrue(difference<1e-10,'Complex Series Z ABCD not equal S with  Z0=list different, default K')
    def testS2ABCDComplexZComplexZ0matrix(self):
        R=23+1j*134
        ABCD=[[1,-R],[0,1]]
        Z0=array([[25+1j*34,0.0],[0.0,95.-1j*91]])
        difference = linalg.norm(si.cvt.S2ABCD(si.dev.SeriesZZ0K(R,Z0),Z0)-array(ABCD))
        self.assertTrue(difference<1e-10,'Complex Series Z ABCD not equal S with  Z0=list different, default K')
    def testShuntZ(self):
        """
        This test tests the s-parameters of the shunt z by building a circuit using the system descriptions
        and computing the s-parameters that way and comparing to those computed through the normal calculation
        """
        Z=23+43*1j
        normalResult = array(si.dev.ShuntZTwoPort(Z))
        D=si.sd.SystemDescription()
        D.AddDevice('D1',2,si.dev.SeriesZ(Z))
        D.AddDevice('G1',1,si.dev.Ground())
        D.ConnectDevicePort('D1',2,'G1',1)
        D.AddPort('D1',1,1)
        D.AddPort('D1',1,2)
        theRealResult=array(si.sd.SystemSParametersNumeric(D).SParameters())
        difference = linalg.norm(normalResult-theRealResult)
        self.assertTrue(difference<1e-10,'Shunt Z incorrect')
    def testZ2SComplexZComplexZ0matrix(self):
        R=23+1j*134
        Z=[[R,R],[R,R]]
        Z0=array([[25+1j*34,0.0],[0.0,95.-1j*91]])
        difference = linalg.norm(si.dev.ShuntZZ0K(R,Z0)-array(si.cvt.Z2S(Z,Z0)))
        self.assertTrue(difference<1e-10,'Complex Series Z Z not equal S with  Z0=list different, default K')
    def testS2ZComplexZComplexZ0matrix(self):
        R=23+1j*134
        Z=[[R,R],[R,R]]
        Z0=array([[25+1j*34,0.0],[0.0,95.-1j*91]])
        difference = linalg.norm(si.cvt.S2Z(si.dev.ShuntZZ0K(R,Z0),Z0)-array(Z))
        self.assertTrue(difference<1e-10,'Complex Series Z Z not equal S with  Z0=list different, default K')
    def testZ2SComplexZComplexZ0List(self):
        R=23+1j*134
        Z=[[R,R],[R,R]]
        Z0=[25+1j*34,95.-1j*91]
        difference = linalg.norm(si.dev.ShuntZZ0K(R,Z0)-array(si.cvt.Z2S(Z,Z0)))
        self.assertTrue(difference<0.0001,'Complex Series Z ABCD not equal S with  Z0=list different, default K')
    def testS2ZComplexZComplexZ0List(self):
        R=23+1j*134
        Z=[[R,R],[R,R]]
        Z0=[25+1j*34,95.-1j*91]
        difference = linalg.norm(si.cvt.S2Z(si.dev.ShuntZZ0K(R,Z0),Z0)-array(Z))
        self.assertTrue(difference<0.0001,'Complex Series Z ABCD not equal S with  Z0=list different, default K')
    def testY2SComplexZComplexZ0matrix(self):
        R=23+1j*134
        Y=[[1./R,-1./R],[-1./R,1./R]]
        Z0=array([[25+1j*34,0.0],[0.0,95.-1j*91]])
        difference = linalg.norm(si.dev.SeriesZZ0K(R,Z0)-array(si.cvt.Y2S(Y,Z0)))
        self.assertTrue(difference<1e-10,'Complex Series Z Z not equal S with  Z0=list different, default K')
    def testS2YComplexZComplexZ0matrix(self):
        R=23+1j*134
        Y=[[1./R,-1./R],[-1./R,1./R]]
        Z0=array([[25+1j*34,0.0],[0.0,95.-1j*91]])
        difference = linalg.norm(si.cvt.S2Y(si.dev.SeriesZZ0K(R,Z0),Z0)-array(Y))
        self.assertTrue(difference<1e-10,'Complex Series Z Z not equal S with  Z0=list different, default K')
    def testY2SComplexZComplexZ0List(self):
        R=23+1j*134
        Y=[[1./R,-1./R],[-1./R,1./R]]
        Z0=[25+1j*34,95.-1j*91]
        difference = linalg.norm(si.dev.SeriesZZ0K(R,Z0)-array(si.cvt.Y2S(Y,Z0)))
        self.assertTrue(difference<0.0001,'Complex Series Z ABCD not equal S with  Z0=list different, default K')
    def testS2YComplexZComplexZ0List(self):
        R=23+1j*134
        Y=[[1./R,-1./R],[-1./R,1./R]]
        Z0=[25+1j*34,95.-1j*91]
        difference = linalg.norm(si.cvt.S2Y(si.dev.SeriesZZ0K(R,Z0),Z0)-array(Y))
        self.assertTrue(difference<0.0001,'Complex Series Z ABCD not equal S with  Z0=list different, default K')
    def testSw2SpDefault(self):
        Sw=[[1,2],[3,4]]
        Sp=si.cvt.Sw2Sp(Sw)
        difference = linalg.norm(array(Sw)-array(Sp))
        self.assertTrue(difference<0.0001,'Sw2Sp incorrect with default')
    def testSp2SwDefault(self):
        Sp=[[1,2],[3,4]]
        Sw=si.cvt.Sp2Sw(Sp)
        difference = linalg.norm(array(Sw)-array(Sp))
        self.assertTrue(difference<0.0001,'Sp2Sw incorrect with default')
    def testSw2SpComplexSameZ0wZ0pDefaultKpKw(self):
        Sw=[[0.3+0.06*1j,0.811+0.268*1j],[0.325-0.693*1j,-0.967+0.278*1j]]
        Sp=[[0.308+0.108*1j,0.672-0.106*1j],[-0.022-0.61*1j,0.34+1.078*1j]]
        Z0=[0.567+0.04*1j,0.752+0.912*1j]
        Spcalc=si.cvt.Sw2Sp(Sw,Z0)
        difference = linalg.norm(array(Spcalc)-array(Sp))
        self.assertTrue(difference<0.005,'Sw2Sp incorrect with same Z0 default Kp Kw')
    def testSp2SwComplexSameZ0wZ0pDefaultKpKw(self):
        Sw=[[0.3+0.06*1j,0.811+0.268*1j],[0.325-0.693*1j,-0.967+0.278*1j]]
        Sp=[[0.308+0.108*1j,0.672-0.106*1j],[-0.022-0.61*1j,0.34+1.078*1j]]
        Z0=[0.567+0.04*1j,0.752+0.912*1j]
        Swcalc=si.cvt.Sp2Sw(Sp,Z0)
        difference = linalg.norm(array(Swcalc)-array(Sw))
        self.assertTrue(difference<0.005,'Sp2Sw incorrect with same Z0 default Kp Kw')
    def testSw2SpComplexDifferentZ0wZ0pDefaultKpKw(self):
        Sw=[[-0.13-0.459*1j,0.935+0.614*1j],[0.646-0.767*1j,-0.888+0.555*1j]]
        Sp=[[0.308+0.108*1j,0.672-0.106*1j],[-0.022-0.61*1j,0.34+1.078*1j]]
        Z0w=[0.724+0.559*1j,0.994+0.223*1j]
        Z0p=[0.567+0.04*1j,0.752+0.912*1j]
        Spcalc=si.cvt.Sw2Sp(Sw,Z0w,Z0p)
        difference = linalg.norm(array(Spcalc)-array(Sp))
        self.assertTrue(difference<0.005,'Sw2Sp incorrect with different Z0 default Kp Kw')
    def testSp2SwComplexDifferentZ0wZ0pDefaultKpKw(self):
        Sw=[[-0.13-0.459*1j,0.935+0.614*1j],[0.646-0.767*1j,-0.888+0.555*1j]]
        Sp=[[0.308+0.108*1j,0.672-0.106*1j],[-0.022-0.61*1j,0.34+1.078*1j]]
        Z0w=[0.724+0.559*1j,0.994+0.223*1j]
        Z0p=[0.567+0.04*1j,0.752+0.912*1j]
        Swcalc=si.cvt.Sp2Sw(Sp,Z0w,Z0p)
        difference = linalg.norm(array(Swcalc)-array(Sw))
        self.assertTrue(difference<0.005,'Sp2Sw incorrect with different Z0 default Kp Kw')
    def testSw2SpComplexDifferentZ0wZ0pKwDefaultKp(self):
        Sw=[[-0.13-0.459*1j,0.039-0.487*1j],[0.827+2.14*1j,-0.888+0.555*1j]]
        Sp=[[0.308+0.108*1j,0.672-0.106*1j],[-0.022-0.61*1j,0.34+1.078*1j]]
        Z0w=[0.724+0.559*1j,0.994+0.223*1j]
        Z0p=[0.567+0.04*1j,0.752+0.912*1j]
        Kw=[0.354-0.982*1j,-0.448+0.176*1j]
        Spcalc=si.cvt.Sw2Sp(Sw,Z0w,Z0p,Kw)
        difference = linalg.norm(array(Spcalc)-array(Sp))
        self.assertTrue(difference<0.006,'Sw2Sp incorrect with different Z0, Kw specified, default Kp')
    def testSp2SwComplexDifferentZ0wZ0pKwDefaultKpKw(self):
        Sw=[[-0.13-0.459*1j,0.039-0.487*1j],[0.827+2.14*1j,-0.888+0.555*1j]]
        Sp=[[0.308+0.108*1j,0.672-0.106*1j],[-0.022-0.61*1j,0.34+1.078*1j]]
        Z0w=[0.724+0.559*1j,0.994+0.223*1j]
        Z0p=[0.567+0.04*1j,0.752+0.912*1j]
        Kw=[0.354-0.982*1j,-0.448+0.176*1j]
        Swcalc=si.cvt.Sp2Sw(Sp,Z0w,Z0p,Kw)
        difference = linalg.norm(array(Swcalc)-array(Sw))
        self.assertTrue(difference<0.006,'Sp2Sw incorrect with different Z0, Kw specified, default Kp')
    @unittest.expectedFailure
    def testSw2SpComplexDifferentZ0wZ0pKwKp(self):
        """failure is expected because Kp is now forced to be sqrt(abs(Re(Z0))) for power waves"""
        Sw=[[-0.13-0.459*1j,0.039-0.487*1j],[0.827+2.14*1j,-0.888+0.555*1j]]
        Sp=[[0.308+0.108*1j,0.074-0.012*1j],[-0.205-5.548*1j,0.34+1.078*1j]]
        Z0w=[0.724+0.559*1j,0.994+0.223*1j]
        Z0p=[0.567+0.04*1j,0.752+0.912*1j]
        Kw=[0.354-0.982*1j,-0.448+0.176*1j]
        Kp=[0.451,0.057]
        self.assertFalse(linalg.norm(array([sqrt(abs(Z0.real)) for Z0 in Z0p])-array(Kp))<0.008,"Kp was stated properly")
        Spcalc=si.cvt.Sw2Sp(Sw,Z0w,Z0p,Kw)
        difference = linalg.norm(array(Spcalc)-array(Sp))
        self.assertTrue(difference<0.008,'Sw2Sp incorrect with different Z0, Kw, Kp specified')
    @unittest.expectedFailure
    def testSp2SwComplexDifferentZ0wZ0pKwKpKw(self):
        """failure is expected because Kp is now forced to be sqrt(abs(Re(Z0))) for power waves"""
        Sw=[[-0.13-0.459*1j,0.039-0.487*1j],[0.827+2.14*1j,-0.888+0.555*1j]]
        Sp=[[0.308+0.108*1j,0.074-0.012*1j],[-0.205-5.548*1j,0.34+1.078*1j]]
        Z0w=[0.724+0.559*1j,0.994+0.223*1j]
        Z0p=[0.567+0.04*1j,0.752+0.912*1j]
        Kw=[0.354-0.982*1j,-0.448+0.176*1j]
        Kp=[0.451,0.057]
        self.assertFalse(linalg.norm(array([sqrt(abs(Z0.real)) for Z0 in Z0p])-array(Kp))<0.008,"Kp was stated properly")
        Swcalc=si.cvt.Sp2Sw(Sp,Z0w,Z0p,Kw)
        difference = linalg.norm(array(Swcalc)-array(Sw))
        self.assertTrue(difference<0.008,'Sp2Sw incorrect with different Z0, Kw, Kp specified')
    def testSw2SpComplexSingleZ0SameZ0wZ0pDefaultKpKw(self):
        Sw=[[-0.296-0.173*1j,1.251+0.89*1j],[0.926-1.018*1j,-1.401+0.604*1j]]
        Sp=[[-0.302-0.082*1j,1.307+0.799*1j],[0.851-1.078*1j,-1.348+0.768*1j]]
        Z0=0.567+0.04*1j
        Spcalc=si.cvt.Sw2Sp(Sw,Z0)
        difference = linalg.norm(array(Spcalc)-array(Sp))
        self.assertTrue(difference<0.005,'Sw2Sp incorrect with same single Z0 default Kp Kw')
    def testSp2SwComplexSingleZ0SameZ0wZ0pDefaultKpKw(self):
        Sw=[[-0.296-0.173*1j,1.251+0.89*1j],[0.926-1.018*1j,-1.401+0.604*1j]]
        Sp=[[-0.302-0.082*1j,1.307+0.799*1j],[0.851-1.078*1j,-1.348+0.768*1j]]
        Z0=0.567+0.04*1j
        Swcalc=si.cvt.Sp2Sw(Sp,Z0)
        difference = linalg.norm(array(Swcalc)-array(Sw))
        self.assertTrue(difference<0.005,'Sp2Sw incorrect with same single Z0 default Kp Kw')
    def testSw2SpComplexSingleDifferentZ0wZ0pDefaultKpKw(self):
        Sw=[[0.692-0.523*1j,1.011+0.399*1j],[0.464-0.857*1j,0.064+0.198*1j]]
        Sp=[[-0.302-0.082*1j,1.307+0.799*1j],[0.851-1.078*1j,-1.348+0.768*1j]]
        Z0p=0.567+0.04*1j
        Z0w=-0.468+0.68*1j
        Spcalc=si.cvt.Sw2Sp(Sw,Z0w,Z0p)
        difference = linalg.norm(array(Spcalc)-array(Sp))
        self.assertTrue(difference<0.005,'Sw2Sp incorrect with different single Z0w, Z0p default Kp Kw')
    def testSp2SwComplexSingleDifferentZ0wZ0pDefaultKpKw(self):
        Sw=[[0.692-0.523*1j,1.011+0.399*1j],[0.464-0.857*1j,0.064+0.198*1j]]
        Sp=[[-0.302-0.082*1j,1.307+0.799*1j],[0.851-1.078*1j,-1.348+0.768*1j]]
        Z0p=0.567+0.04*1j
        Z0w=-0.468+0.68*1j
        Swcalc=si.cvt.Sp2Sw(Sp,Z0w,Z0p)
        difference = linalg.norm(array(Swcalc)-array(Sw))
        self.assertTrue(difference<0.005,'Sp2Sw incorrect with different single Z0w, Z0p default Kp Kw')
    def testSw2SpComplexSingleDifferentZ0wZ0pKwDefaultKp(self):
        Sw=[[0.692-0.523*1j,1.011+0.399*1j],[0.464-0.857*1j,0.064+0.198*1j]]
        Sp=[[-0.302-0.082*1j,1.307+0.799*1j],[0.851-1.078*1j,-1.348+0.768*1j]]
        Z0p=0.567+0.04*1j
        Z0w=-0.468+0.68*1j
        Kw=0.423+0.804*1j
        Spcalc=si.cvt.Sw2Sp(Sw,Z0w,Z0p,Kw)
        difference = linalg.norm(array(Spcalc)-array(Sp))
        self.assertTrue(difference<0.005,'Sw2Sp incorrect with different single Z0w, Z0p, Kw default Kp')
    def testSp2SwComplexSingleDifferentZ0wZ0pKwDefaultKp(self):
        Sw=[[0.692-0.523*1j,1.011+0.399*1j],[0.464-0.857*1j,0.064+0.198*1j]]
        Sp=[[-0.302-0.082*1j,1.307+0.799*1j],[0.851-1.078*1j,-1.348+0.768*1j]]
        Z0p=0.567+0.04*1j
        Z0w=-0.468+0.68*1j
        Kw=0.423+0.804*1j
        Swcalc=si.cvt.Sp2Sw(Sp,Z0w,Z0p,Kw)
        difference = linalg.norm(array(Swcalc)-array(Sw))
        self.assertTrue(difference<0.005,'Sp2Sw incorrect with different single Z0w, Z0p, Kw default Kp ')
    def testSw2SpComplexSingleDifferentZ0wZ0pKwKp(self):
        Sw=[[0.692-0.523*1j,1.011+0.399*1j],[0.464-0.857*1j,0.064+0.198*1j]]
        Sp=[[-0.302-0.082*1j,1.307+0.799*1j],[0.851-1.078*1j,-1.348+0.768*1j]]
        Z0p=0.567+0.04*1j
        Z0w=-0.468+0.68*1j
        Kw=0.423+0.804*1j
        Kp=0.753
        Spcalc=si.cvt.Sw2Sp(Sw,Z0w,Z0p,Kw)
        difference = linalg.norm(array(Spcalc)-array(Sp))
        self.assertTrue(difference<0.005,'Sw2Sp incorrect with different single Z0w, Z0p, Kw default Kp')
    def testSp2SwComplexSingleDifferentZ0wZ0pKwKp(self):
        Sw=[[0.692-0.523*1j,1.011+0.399*1j],[0.464-0.857*1j,0.064+0.198*1j]]
        Sp=[[-0.302-0.082*1j,1.307+0.799*1j],[0.851-1.078*1j,-1.348+0.768*1j]]
        Z0p=0.567+0.04*1j
        Z0w=-0.468+0.68*1j
        Kw=0.423+0.804*1j
        Kp=0.753
        Swcalc=si.cvt.Sp2Sw(Sp,Z0w,Z0p,Kw)
        difference = linalg.norm(array(Swcalc)-array(Sw))
        self.assertTrue(difference<0.005,'Sp2Sw incorrect with different single Z0w, Z0p, Kw default Kp ')
    def testWriteZ0KHelperCode(self):
        fileName="../../../SignalIntegrity/Lib/Conversions/Z0KHelper.py"
        className=''
        defName=['Z0KHelper']
        self.WriteClassCode(fileName,className,defName)
    def testWriteZ0KHelperPWCode(self):
        fileName="../../../SignalIntegrity/Lib/Conversions/Z0KHelperPW.py"
        className=''
        defName=['Z0KHelperPW']
        self.WriteClassCode(fileName,className,defName)



if __name__ == '__main__':
    unittest.main()

