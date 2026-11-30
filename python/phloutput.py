from matplotlib.pyplot import *
import h5py
import numpy as np
import glob
import os
import re
from mpl_toolkits.axes_grid1 import make_axes_locatable
from scipy.interpolate import interp1d
import scipy
from mpl_toolkits.axes_grid1 import make_axes_locatable
from scipy.ndimage import zoom
from matplotlib.colors import LogNorm
from phleos import *

ptwidth = 255.114
ptheight = 705
ptwidthp = 521.5744745987562 
inchpt = 0.0138889

width = ptwidth * inchpt
pwidth = ptwidthp * inchpt
height = ptheight * inchpt
scrdpi = 100
savedpi = 300

ichx_g = 10
ichy_g = 10
cb_size_g = 0.4
fontsize = 15
label_fontsize = 1.1*fontsize
legend_fontsize = 0.9*fontsize
rcParams['font.size'] = fontsize
rcParams['axes.titlesize'] = label_fontsize
rcParams['axes.labelsize'] = label_fontsize
rcParams['legend.fontsize'] = legend_fontsize
rcParams["legend.labelspacing"] = 0.4
rcParams['xtick.labelsize'] = fontsize
rcParams['ytick.labelsize'] = fontsize
rcParams['legend.frameon'] = True
rcParams['legend.facecolor'] = 'white'
rcParams['legend.framealpha'] = 0.8
rcParams['legend.fancybox'] = True
rcParams['legend.edgecolor'] = 'lightgray'
rcParams['lines.linewidth'] = 1.
rc('text', usetex=True)
rc('text.latex', preamble=r'\usepackage{txfonts}'+ r'\usepackage{bm}'+ r'\newcommand{\mach}[0]{\mathcal{M}}')

#---------------------------------------------------------------------------------------

def generate_grid_free(nx,ny,deltax,deltay,dx,dy,aE,aW,aS,aN,single_column=False):

    px = nx*deltax + (nx-1)*dx + aE + aW
    py = ny*deltay + (ny-1)*dy + aN + aS

    s = aS/py
    n = aN/py
    e = aE/px
    w = aW/px

    if(single_column):
     fig,axs=subplots(ny,nx,\
     figsize=(px*width,py*width), dpi=scrdpi)
    else:
     fig,axs=subplots(ny,nx,\
     figsize=(px*pwidth,py*pwidth), dpi=scrdpi)

    fig.subplots_adjust(bottom=s,top=1-n,left=w,right=1-e,wspace=dx/deltax, hspace=dy/deltay)

    return fig,axs,[w,s,n,e],px,py

#---------------------------------------------------------------------------------------

CONST_RGAS = 8.31446261815324e7
CONST_RAD = 7.565733250280004e-15
CONST_GRAV = 6.67430e-8
CONST_RSUN = 6.95660e10
CONST_PI = 3.141592653589793238
CONST_C = 2.99792458e10
CONST_AV = 6.02214076e23
CONST_QE = 4.803204712570263e-10
CONST_KB = 1.380649e-16
CONST_MU = 1.66053906892e-24
CONST_H = 6.62607015e-27

#---------------------------------------------------------------------------------------

try:
 data = os.environ['PHLEGETHONDATA'].split(os.pathsep)[0]
except KeyError:
 data = '../../data/'

# Cache expensive EOS table loads across multiple snapshot reads.
_EOS_TABLE_CACHE = {}

#######################################################################################
# userdef-output class
#######################################################################################

def ud_read_data(file,n1):
    
    f = open(file,'rb')
    data = np.fromfile(file=f,dtype='f8')
    nvars = round(data.shape[0]/n1)
    shape = (n1,nvars)
    data = data.reshape(shape)
    f.close()
    u = data[:, :]
    del data
    data = u.astype(np.float64, copy=False)
    return data

class Udo:

    def __init__(self,dire='./udos'):

        self.dir = dire

        list_dir = os.listdir(dire)
        probes = [entry for entry in list_dir if entry.startswith("udo")]

        idx_probes = []
        for probe in probes:
         nb = re.findall(r'\d+',probe)
         idx_probes.append(int(nb[0]))

        self.idx_probes = np.array(sorted(idx_probes))

        nvalues = {}
        for step in self.idx_probes:
            path = os.path.join(dire, 'udo_%d.dat'%(step))
            nvalues[step] = os.path.getsize(path)//8

        first_step = self.idx_probes[0]
        last_step = self.idx_probes[-1]
        nvars = nvalues[first_step]//(first_step+1)

        first_file_ok = nvars > 0
        for step in self.idx_probes:
            if first_file_ok and (nvalues[step] % nvars != 0 or nvalues[step]//nvars > step+1):
                first_file_ok = False
        if not first_file_ok:
            raise ValueError('udo files in %s are inconsistent: the first file does not start at '
                             'step 0 (probably overwritten by a restart)'%(dire))

        self.nrows = {}
        for step in self.idx_probes:
            self.nrows[step] = nvalues[step]//nvars

        self.segments = None
        normal_layout = True
        idx_pvs = 0
        for step in self.idx_probes:
            if nvalues[step] != (step+1-idx_pvs)*nvars:
                normal_layout = False
            idx_pvs = step+1
        if normal_layout:
            return

        self.segments = [(last_step, self.nrows[last_step])]
        current = last_step
        while current > first_step:

            step_before = current - self.nrows[current]

            next_file = None
            for step in self.idx_probes:
                file_start = step - self.nrows[step] + 1
                if file_start <= step_before <= step:
                    next_file = step
                    break

            if next_file is None:
                for step in self.idx_probes:
                    if step < step_before:
                        next_file = step
                print('WARNING: no udo data for the steps %d ... %d, they are missing '
                      'in the time series'%(next_file+1, step_before))

            file_start = next_file - self.nrows[next_file] + 1
            rows_to_use = step_before - file_start + 1
            if rows_to_use > self.nrows[next_file]:
                rows_to_use = self.nrows[next_file]

            self.segments.append((next_file, rows_to_use))
            current = next_file

        self.segments.reverse()

    def time_series(self,idx_var):

        signal = []

        if self.segments is not None:
          for step, rows_to_use in self.segments:
            pp_path = os.path.join(self.dir, 'udo_%d.dat'%(step))
            pp = read_data(pp_path,self.nrows[step])
            signal.extend(pp[:rows_to_use,idx_var])
          return np.array(signal)

        idx_pvs = 0
        for index in self.idx_probes:
          nelmts = index+1-idx_pvs
          idx_pvs = index+1
          pp_path = os.path.join(self.dir, 'udo_%d.dat'%(index))
          pp = read_data(pp_path,nelmts)
          signal.extend(pp[:,idx_var])

        return np.array(signal)

#######################################################################################
# point-probe class
#######################################################################################

def read_data(file,n1):
    
    f = open(file,'rb')
    data = np.fromfile(file=f,dtype='f8')
    nvars = round(data.shape[0]/n1)
    shape = (n1,nvars)
    data = data.reshape(shape)
    f.close()
    u = data[:, :]
    del data
    data = u.astype(np.float64, copy=False)
    return data

class Probe:

    def __init__(self,nprobe=1,dire='./pps'):

        self.nprobe = nprobe
        self.dir = dire

        list_dir = os.listdir(dire)
        probes = [entry for entry in list_dir if entry.startswith("pp%d"%(self.nprobe))]

        idx_probes = []
        for probe in probes:
         nb = re.findall(r'\d+',probe)
         idx_probes.append(int(nb[1]))

        self.idx_probes = np.array(sorted(idx_probes))

    def time_series(self,idx_var=0):

        signal = []
        t = []

        idx_pvs = 0
        for index in self.idx_probes:
          nelmts = index+1-idx_pvs
          idx_pvs = index+1
          pp_path = os.path.join(self.dir, 'pp%d_%d.dat'%(self.nprobe,index))
          pp = read_data(pp_path,nelmts)
          signal.extend(pp[:,idx_var])
          t.extend(pp[:,-1])

        t = np.array(t)

        self.dt = np.gradient(t)
        self.t = t
        self.signal = np.array(signal)

    def power_spectrum(self,tini,tfin,Nw=11,subtract_base=True):

         ki = np.where((self.t>=tini) &(self.t<=tfin))[0]
         self.t_cut = self.t[ki]
         self.signal_cut = self.signal[ki]
         self.dt_cut = self.dt[ki]

         if(subtract_base):
          c = np.polyfit(self.t_cut,self.signal_cut,2)
          self.signal_cut -= np.poly1d(c)(self.t_cut)

         n = len(self.signal_cut)

         window_func = np.hanning
         window = window_func(n)
         f = np.fft.fftfreq(n, d=self.dt_cut)
         p = np.abs(np.fft.fft(self.signal_cut*window))**2

         sl = np.s_[0:n//2-1]
         self.freq = f[sl]
         p = p[sl]

         self.pow = np.convolve(p, np.ones(Nw)/Nw, mode='same')
                                                                    
#######################################################################################
# h5spj class
#######################################################################################

def spj_list(path=""):

   filelist = glob.glob(os.path.join(path,'*.h5'))
   files = []

   for file in filelist:
     f = os.path.basename(file)
     m = re.search('spj_n([0-9]{5,})\\.(h5)$', f)
     if m:
       files.append((int(m.group(1)), f))

   files.sort(key=lambda x: x[0])

   return files
 
class h5spj:

    def __init__(self,filename,path='./spjs',path_to_grids='./grids',mode='i',data_path=data,helm_table='helm_table_timmes_x2.dat',pig_table='401x401_pig_table_h2_offset.dat',
    NRHO=541,NT=201,NX=6,LOGRHOMIN=-12.0,LOGRHOMAX=15.0,LOGTMIN=3.0,LOGTMAX=13.0,XMIN=0.0,XMAX=0.723):

        if(mode=='n'):
            filename = os.path.join(path, 'spj_n{:05}.h5'.format(filename))
        elif(mode=='i'):
            filename = spj_list(path=path)[filename][1]
        else:
          raise ValueError('Unknown mode' + str(mode),': mode must be n or i')

        filename = os.path.join(path, filename)
        self.grid = h5py.File(filename,"r")['grid']

        self.time = self.grid['time'][()]
        self.dt = self.grid['dt'][()]
        self.step = self.grid['step'][()]
        self.r = self.grid['r'][()]
        self.nhydro = self.grid['nhydro'][()]

        self.grid0 = h5grid(0,path=path_to_grids,data_path=data_path,helm_table=helm_table,pig_table=pig_table,
        NRHO=NRHO,NT=NT,NX=NX,LOGRHOMIN=LOGRHOMIN,LOGRHOMAX=LOGRHOMAX,LOGTMIN=LOGTMIN,LOGTMAX=LOGTMAX,XMIN=XMIN,XMAX=XMAX)

        self.eos_evaluated = False

        self.vars = []
        self.phi = []
        self.theta = []
        self.phi_vec = []
        self.theta_vec = []

        for ir in range(len(self.r)):
 
         self.plane = h5py.File(filename,"r")['plane_{:05}'.format(ir+1)]
         self.phi.append(self.plane['phi'][()])
         self.theta.append(self.plane['theta'][()])
         phiv,thetav = np.meshgrid(self.phi[ir],self.theta[ir])
         self.phi_vec.append(phiv)
         self.theta_vec.append(thetav)
         self.vars.append(self.plane['vars'][()])

    def coords(self,ir=0):
        x = self.r[ir]*np.sin(self.theta_vec[ir])*np.cos(self.phi_vec[ir])
        y = self.r[ir]*np.sin(self.theta_vec[ir])*np.sin(self.phi_vec[ir])
        z = self.r[ir]*np.cos(self.theta_vec[ir])
        self.ir = ir
        return x,y,z

    def prim(self,ir=0):
        self.ir = ir
        return self.vars[ir][:,:,:self.nhydro]

    def bfield(self,ir=0):
        self.ir = ir
        return self.vars[ir][:,:,-3:]

    def br(self,ir=0):

        x,y,z=self.coords(ir=ir)
        b = self.bfield(ir=ir)
        return (x*b[:,:,0]+y*b[:,:,1]+z*b[:,:,2])/self.r[ir]

    def bh(self,ir=0):
        return np.sqrt(self.abs_bfield(ir=ir)**2-self.br(ir=ir)**2)

    def T(self,ir=0):
        self.ir = ir
        return self.vars[ir][:,:,self.nhydro]

    def rho(self,ir=0):
        return self.prim(ir=ir)[:,:,self.grid0.i_rho]

    def vel(self,ir=0):
        return self.prim(ir=ir)[:,:,self.grid0.i_vx1:self.grid0.i_vx3+1]
 
    def vr(self,ir=0):

        x,y,z=self.coords(ir=ir)
        v = self.vel(ir=ir)
        return (x*v[:,:,0]+y*v[:,:,1]+z*v[:,:,2])/self.r[ir]

    def vh(self,ir=0):
        return np.sqrt(self.abs_vel(ir=ir)**2-self.vr(ir=ir)**2)

    def mom(self,ir=0):
        return self.rho(ir=ir)*self.vel(ir=ir)

    def abs_vel(self,ir=0):
        return np.sqrt(np.sum(self.vel(ir=ir)**2,axis=2))
 
    def P(self,ir=0):
        return self.prim(ir=ir)[:,:,self.grid0.i_p]

    def asc(self,ir=0):
        return self.prim(ir=ir)[:,:,self.grid0.i_as1:]

    def X_species(self,ir=0):
        return self.prim(ir=ir)[:,:,self.grid0.i_X1:self.grid0.i_X1+self.grid0.nspecies]

    def ye(self,ir=0):

        if(self.grid0.advect_yeiabar=='true'):
            return self.prim(ir=ir)[:,:,self.grid0.i_ye]
        elif(self.grid0.advect_species=='true'):
          X = self.X_species(ir=ir)
          ye = 0.0
          for i in range(self.grid0.nspecies):
            ye += X[:,:,i]*self.grid0.Z[i]/self.grid0.A[i]
          return ye
        else:
          if(self.grid0.use_pig=='true'):
           return np.ones_like(self.rho(ir=ir))
          else:
           return np.ones_like(self.rho(ir=ir))*0.5

    def abar(self,ir=0):

        if(self.grid0.advect_yeiabar=='true'):
            return 1.0/self.prim(ir=ir)[:,:,self.grid0.i_iabar]
        elif(self.grid0.advect_species=='true'):
          X = self.X_species(ir=ir)
          iabar = 0.0
          for i in range(self.grid0.nspecies):
            iabar += X[:,:,i]/self.grid0.A[i]
          return 1.0/iabar
        else:
          if(self.grid0.use_pig=='true'):
           return np.ones_like(self.rho(ir=ir))
          elif(self.grid0.use_pig_xvar=='true'):
           return self.asc(ir=ir)[0]
          else:
           return np.ones_like(self.rho(ir=ir))*(self.grid0.mub/(1.0-self.grid0.mub/2.0))

    def zbar(self,ir=0):

        abar = self.abar(ir=ir) 
        ye = self.ye(ir=ir)
        return ye*abar
    
    def mu(self,ir=0):

        if(self.grid0.use_pig=='true' or self.grid0.use_pig_xvar=='true'):
         rho = self.rho(ir=ir) 
         T = self.T(ir=ir)
         P = self.P(ir=ir)
         mu = (rho*CONST_RGAS*T)/(P-CONST_RAD*T**4/3.0)
        else:
         abar = self.abar(ir=ir)
         zbar = self.zbar(ir=ir)
         mu = abar / (zbar+1.0)
        return mu

    def emag(self,ir=0):
        return 0.5*np.sum(self.bfield(ir=ir)**2,axis=2)
 
    def abs_bfield(self,ir=0):
        return np.sqrt(2.0*self.emag(ir=ir))
   
    def eint(self,ir=0):

        rho = self.rho(ir=ir)
        T = self.T(ir=ir)
        abar = self.abar(ir=ir)
        zbar = self.zbar(ir=ir)

        self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
        gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)

        return self.full[id_E]

    def enthalpy(self,ir=0):

        rho = self.rho(ir=ir)
        eint = self.eint(ir=ir)
        P = self.P(ir=ir)
        return rho*eint+P

    def ekin(self,ir=0):

        vel = self.vel(ir=ir)
        rho = self.rho(ir=ir)

        return 0.5*rho*np.sum(vel**2,axis=2)

    def sound(self,ir=0):

        rho = self.rho(ir=ir)
        T = self.T(ir=ir)
        abar = self.abar(ir=ir)
        zbar = self.zbar(ir=ir)

        self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
        gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)

        return self.full[id_sound]

    def mach(self,ir=0):
        return self.abs_vel(ir=ir)/self.sound(ir=ir)

    def mach_vec(self,ir=0):
        return self.vel(ir=ir)/self.sound(ir=ir)

    def cp(self,ir=0):

        rho = self.rho(ir=ir)
        T = self.T(ir=ir)
        abar = self.abar(ir=ir)
        zbar = self.zbar(ir=ir)

        self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
        gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)

        return self.full[id_cp]

    def cv(self,ir=0):

        rho = self.rho(ir=ir)
        T = self.T(ir=ir)
        abar = self.abar(ir=ir)
        zbar = self.zbar(ir=ir)

        self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
        gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)

        return self.full[id_cv]

    def nabla_ad(self,ir=0):

        rho = self.rho(ir=ir)
        T = self.T(ir=ir)
        abar = self.abar(ir=ir)
        zbar = self.zbar(ir=ir)

        self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
        gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
        self.eos_evaluated = True

        return self.full[id_nabla_ad]

    def s(self,ir=0):

        rho = self.rho(ir=ir)
        T = self.T(ir=ir)
        abar = self.abar(ir=ir)
        zbar = self.zbar(ir=ir)

        self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
        gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
        self.eos_evaluated = True

        return self.full[id_s]

    def delta(self,ir=0):

        rho = self.rho(ir=ir)
        T = self.T(ir=ir)
        abar = self.abar(ir=ir)
        zbar = self.zbar(ir=ir)

        self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
        gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
        self.eos_evaluated = True

        return self.full[id_delta]

    def phi(self,ir=0):

        rho = self.rho(ir=ir)
        T = self.T(ir=ir)
        abar = self.abar(ir=ir)
        zbar = self.zbar(ir=ir)

        self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
        gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
        self.eos_evaluated = True

        return self.full[id_phi]

    def gamma1(self,ir=0):

        rho = self.rho(ir=ir)
        T = self.T(ir=ir)
        abar = self.abar(ir=ir)
        zbar = self.zbar(ir=ir)

        self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
        gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
        self.eos_evaluated = True

        return self.full[id_gam1]

    def gamma2(self,ir=0):

        rho = self.rho(ir=ir)
        T = self.T(ir=ir)
        abar = self.abar(ir=ir)
        zbar = self.zbar(ir=ir)

        self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
        gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
        self.eos_evaluated = True

        return self.full[id_gam2]

    def gamma3(self,ir=0):

        rho = self.rho(ir=ir)
        T = self.T(ir=ir)
        abar = self.abar(ir=ir)
        zbar = self.zbar(ir=ir)

        self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
        gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
        self.eos_evaluated = True

        return self.full[id_gam3]

    def mollweide(self,out,ichx=ichx_g,ichy=ichy_g, \
    figdpi=500,figname=None, \
    cb_lbl='',cb_pad=0.05,cb_pos='horizontal', \
    time_in_days=True, \
    coords_in_Rsun=True, \
    showfig=True, \
    showgrid=False, \
    use_latex=False, \
    fontsize=fontsize, \
    **kwargs):

     label_fontsize = 1.1*fontsize
     legend_fontsize = 0.9*fontsize
     rcParams['font.size'] = fontsize
     rcParams['axes.titlesize'] = label_fontsize
     rcParams['axes.labelsize'] = label_fontsize
     rcParams['legend.fontsize'] = legend_fontsize
     rcParams["legend.labelspacing"] = 0.4
     rcParams['xtick.labelsize'] = fontsize
     rcParams['ytick.labelsize'] = fontsize
     rcParams['legend.frameon'] = True
     rcParams['legend.facecolor'] = 'white'
     rcParams['legend.framealpha'] = 0.8
     rcParams['legend.fancybox'] = True
     rcParams['legend.edgecolor'] = 'lightgray'
     rcParams['lines.linewidth'] = 1.
     rc('text', usetex=use_latex)
     rc('text.latex', preamble=r'\usepackage{txfonts}'+ r'\usepackage{bm}'+ r'\newcommand{\mach}[0]{\mathcal{M}}')

     if(showfig):
      ion()
     else:
      ioff()

     fig = figure(figsize=(ichx,ichy))
     axs = fig.add_subplot(111, projection='mollweide')
 
     lon = np.pi-self.phi_vec[self.ir]
     lat = np.pi/2.0-self.theta_vec[self.ir]

     im = axs.pcolormesh(lon,lat,out,shading='nearest',**kwargs)

     if(time_in_days):
       title = r'$t=%.3f\ [\mathrm{d}]$'%(self.time/86400.0) 
     else:
       title = r'$t=%.3f\ [\mathrm{d}]$'%(self.time) 

     if(coords_in_Rsun):
       title += r'$,\ r=%.3f\ [\mathrm{R}_\odot]$'%(self.r[self.ir]/CONST_RSUN)
     else: 
       title += r'$,\ r=%.3f\ [\mathrm{cm}]$'%(self.r[self.ir])
 
     axs.set_title(title)
    
     colorbar(im,orientation=cb_pos,pad=cb_pad,label=cb_lbl)

     if(showgrid):
      grid(True)
      axs.set_xlabel(r'$\phi$')
      axs.set_ylabel(r'$\theta$')
     else:
      grid(False)
      axs.set_xticklabels([])
      axs.set_yticklabels([])

     if(figname!=None):
      savefig(figname,dpi=figdpi)

     if(showfig):
      show()
     else:
      close()

     rc('text', usetex=False)

#######################################################################################
# h5rprof class
#######################################################################################

ir_rho = 0
ir_P = 1
ir_T = 2
ir_eint = 3

def rprof_list(path=""):

   filelist = glob.glob(os.path.join(path,'*.h5'))
   files = []

   for file in filelist:
     f = os.path.basename(file)
     m = re.search('rprofs_n([0-9]{5,})\\.(h5)$', f)
     if m:
       files.append((int(m.group(1)), f))

   files.sort(key=lambda x: x[0])

   return files

class h5rprof:

    def __init__(self,filename,eval_eos=False,path='./rprofs',path_to_grids='./grids',mode='i',data_path=data,helm_table='helm_table_timmes_x2.dat',pig_table='401x401_pig_table_h2_offset.dat',
    NRHO=541,NT=201,NX=6,LOGRHOMIN=-12.0,LOGRHOMAX=15.0,LOGTMIN=3.0,LOGTMAX=13.0,XMIN=0.0,XMAX=0.723):
        if(mode=='n'):
            filename = os.path.join(path, 'rprofs_n{:05}.h5'.format(filename))
        elif(mode=='i'):
            filename = rprof_list(path=path)[filename][1]
        else:
          raise ValueError('Unknown mode' + str(mode),': mode must be n or i')

        filename = os.path.join(path, filename)
        self.grid = h5py.File(filename,"r")['grid']

        self.time = self.grid['time'][()]
        self.step = self.grid['step'][()]
        self.dt = self.grid['dt'][()]
        self.nas = self.grid['nas'][()]
        self.nspecies = self.grid['nspecies'][()]
        self.nreacs = self.grid['nreacs'][()]
        havg = self.grid['havg'][()]
        self.rf = self.grid['rf'][()]
        self.r = 0.5*(self.rf[1:]+self.rf[:-1])
        self.nr = len(self.r)
        self.area = havg[:,0]
 
        self.dd = {}
 
        self.dd['gr'] = havg[:,1]
        self.dd['epot'] = havg[:,2]
        self.dd['kappa'] = havg[:,3]
        self.dd['edot'] = havg[:,4]
        self.dd['rho'] = havg[:,5]
        self.dd['P'] = havg[:,6]
        self.dd['T'] = havg[:,7]
        self.dd['s'] = havg[:,8]
        self.dd['abar'] = havg[:,9]
        self.dd['ye'] = havg[:,10]
        self.dd['zbar'] = havg[:,11]
        self.dd['rho_rho'] = havg[:,12]
        self.dd['T_T'] = havg[:,13]
        self.dd['P_P'] = havg[:,14]
        self.dd['s_s'] = havg[:,15]
        self.dd['abs_vel'] = havg[:,16]
        self.dd['abs_vh'] = havg[:,17]
        self.dd['rho_vr'] = havg[:,18]
        self.dd['rho_eint'] = havg[:,19]
        self.dd['rho_ekin'] = havg[:,20]
        self.dd['rho_etot'] = havg[:,21]
        self.dd['rho_h'] = havg[:,22]
        self.dd['rho_s'] = havg[:,23]
        self.dd['rho_eint_vr'] = havg[:,24]
        self.dd['rho_ekin_vr'] = havg[:,25]
        self.dd['rho_h_vr'] = havg[:,26]
        self.dd['rho_s_vr'] = havg[:,27]
        self.dd['div_vel'] = havg[:,28]
        self.dd['P_div_vel'] = havg[:,29]
        self.dd['inv_T'] = havg[:,30]
        self.dd['vr'] = havg[:,31]
        self.dd['abar_vr'] = havg[:,32]
        self.dd['zbar_vr'] = havg[:,33]
        self.dd['P_vr'] = havg[:,34]
        self.dd['T_vr'] = havg[:,35]
        self.dd['rho_vel_dot_grav'] = havg[:,36] 
        self.dd['vel_dot_grav'] = havg[:,37]
        self.dd['dTdr'] = havg[:,38]
        self.dd['Kth'] = havg[:,39]
        self.dd['Kth_dTdr'] = havg[:,40]
        self.dd['abar_abar'] = havg[:,41]
        self.dd['edot_nuc'] = havg[:,42]
        self.dd['edot_neu'] = havg[:,43]
        off = 43
        if(self.nreacs>0):
         self.dd['edot_reacs'] = np.zeros((self.nreacs,self.nr))
         for i in range(self.nreacs):
          self.dd['edot_reacs'][i] = havg[:,off+1+i]
        off = 43+self.nreacs
        self.dd['edot_nuc_inv_T'] = havg[:,off+1]
        self.dd['edot_neu_inv_T'] = havg[:,off+2]
        off = 45+self.nreacs
        if(self.nas>0):
         self.dd['rho_X'] = np.zeros((self.nas,self.nr))
         for i in range(self.nas):
          self.dd['rho_X'][i] = havg[:,off+1+i]
        off = 45+self.nreacs+self.nas
        if(self.nas>0):
         self.dd['rho_X_X'] = np.zeros((self.nas,self.nr))
         for i in range(self.nas):
          self.dd['rho_X_X'][i] = havg[:,off+1+i]
        off = 45+self.nreacs+2*self.nas
        if(self.nas>0):
         self.dd['rho_X_vr'] = np.zeros((self.nas,self.nr))
         for i in range(self.nas):
          self.dd['rho_X_vr'][i] = havg[:,off+1+i]
        off = 45+self.nreacs+3*self.nas
        if(self.nspecies>0 and self.nreacs>0) :
         self.dd['rho_Xdot'] = np.zeros((self.nspecies,self.nr))
         for i in range(self.nspecies):
          self.dd['rho_Xdot'][i] = havg[:,off+1+i]
        off = 45+self.nreacs+3*self.nas+self.nspecies
        if(self.nspecies>0 and self.nreacs>0) :
         self.dd['rho_X_Xdot'] = np.zeros((self.nspecies,self.nr))
         for i in range(self.nspecies):
          self.dd['rho_X_Xdot'][i] = havg[:,off+1+i]  
        off = 45+self.nreacs+3*self.nas+2*self.nspecies
        self.dd['rho_vr_vr'] = havg[:,off+1]
        self.dd['rho_vt1'] = havg[:,off+2]
        self.dd['rho_vt1_vt1'] = havg[:,off+3]
        self.dd['rho_vt2'] = havg[:,off+4]
        self.dd['rho_vt2_vt2'] = havg[:,off+5]
        self.dd['emag'] = havg[:,off+6]
        self.dd['br'] = havg[:,off+7]
        self.dd['abs_b'] = havg[:,off+8]
        self.dd['abs_bh'] = havg[:,off+9]
        self.dd['br_br'] =  havg[:,off+10]
        self.dd['bt1'] =  havg[:,off+11]
        self.dd['bt2'] =  havg[:,off+12]
        self.dd['bt1_bt1'] = havg[:,off+13]
        self.dd['bt2_bt2'] = havg[:,off+14]
        self.dd['rho_vr_vt1'] = havg[:,off+15]
        self.dd['rho_vr_vt2'] = havg[:,off+16]
        self.dd['rho_vt1_vt2'] = havg[:,off+17]
        self.dd['br_bt1'] = havg[:,off+18]
        self.dd['br_bt2'] = havg[:,off+19]
        self.dd['bt1_bt2'] = havg[:,off+20]
        self.dd['fpoy'] = havg[:,off+21]
        self.dd['two_rho_ov1'] = havg[:,off+22]
        self.dd['rho_oor1'] = havg[:,off+23]
        self.dd['two_rho_ov2'] = havg[:,off+24]
        self.dd['rho_oor2'] = havg[:,off+25]
        self.dd['two_rho_ov3'] = havg[:,off+26]
        self.dd['rho_oor3'] = havg[:,off+27]
        self.dd['rho_vel_dot_oor'] = havg[:,off+28]
        self.dd['emag_vr'] = havg[:,off+29]
        self.dd['emag_div_vel'] = havg[:,off+30]
        self.dd['b_dot_b_dot_nabla_vel'] = havg[:,off+31]
        self.dd['WL'] = havg[:,off+32]
        self.dd['nus'] = havg[:,off+33]
        self.dd['eta'] = havg[:,off+34]
        self.dd['vel_div_tau'] = havg[:,off+35]
        self.dd['div_tau_vel'] = havg[:,off+36]
        self.dd['eta_J2'] = havg[:,off+37]
        self.dd['b_rot_eta_J'] = -havg[:,off+38]
        
        try:
         self.dd['dXdt_reacs'] = (havg[:,off+39:]).reshape(self.nr,self.nreacs,self.nspecies).transpose(0,2,1)
        except:
         self.dd['dXdt_reacs'] = 0.0

        self.dd['mu'] = self.dd['abar']/(self.dd['zbar']+1.0)

        try:
         self.dd['nabla'] = \
         np.gradient(np.log(self.dd['T']))/np.gradient(np.log(self.dd['P']))
         self.dd['nabla_mu'] = \
         np.gradient(np.log(self.dd['mu']))/np.gradient(np.log(self.dd['P']))
        except:
         self.dd['nabla'] = self.dd['rho']*0.0 
         self.dd['nabla_mu'] = self.dd['rho']*0.0

        self.grid0 = h5grid(0,path=path_to_grids,data_path=data_path,helm_table=helm_table,pig_table=pig_table,NRHO=NRHO,NT=NT,NX=NX,LOGRHOMIN=LOGRHOMIN,LOGRHOMAX=LOGRHOMAX,LOGTMIN=LOGTMIN,LOGTMAX=LOGTMAX,XMIN=XMIN,XMAX=XMAX)

        if(eval_eos):

         if(self.grid0.use_pig_xvar=='true'):
          self.full = rhoT_given(self.grid0.eos_table,self.dd['rho'],self.dd['T'],abar=self.dd['rho_X'][0]/self.dd['rho'],zbar=self.dd['zbar'],
          gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
         else:
          self.full = rhoT_given(self.grid0.eos_table,self.dd['rho'],self.dd['T'],abar=self.dd['abar'],zbar=self.dd['zbar'],
          gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)

         self.dd['dPdrho'] = self.full[id_dPdrho]
         self.dd['dPdT'] = self.full[id_dPdT]
         self.dd['dEdrho'] = self.full[id_dEdrho]
         self.dd['dEdT'] = self.full[id_dEdT]
         self.dd['cv'] = self.full[id_cv]
         self.dd['chiT'] = self.full[id_chiT]
         self.dd['chirho'] = self.full[id_chirho]
         self.dd['gam1'] = self.full[id_gam1]
         self.dd['sound'] = self.full[id_sound]
         self.dd['cp'] = self.full[id_cp]
         self.dd['gam2'] = self.full[id_gam2]
         self.dd['gam3'] = self.full[id_gam3]
         self.dd['nabla_ad'] = self.full[id_nabla_ad]
         self.dd['dsdrho'] = self.full[id_dsdrho]
         self.dd['dsdT'] = self.full[id_dsdT]
         self.dd['delta'] = self.full[id_delta]
         self.dd['etaele'] = self.full[id_eta]
         self.dd['nep'] = self.full[id_nep]
         self.dd['phi'] = self.full[id_phi]
         self.dd['dPdA'] = self.full[id_dPdA]

         self.dd['Schwarzschild'] = self.dd['nabla']-self.dd['nabla_ad']
         self.dd['Ledoux'] = self.dd['nabla']-self.dd['nabla_ad']-self.dd['phi']/self.dd['delta']*self.dd['nabla_mu']
 
         self.dd['game'] = self.dd['P']/self.dd['rho_eint']+1
         self.dd['gamc'] = self.dd['rho']*self.dd['sound']**2/self.dd['P']

def ra_iles(i1,i2,delta=1,path='./rprofs',filename=None,
path_to_grids='./grids',mode='i',data_path=data,helm_table='helm_table_timmes_x2.dat',pig_table='401x401_pig_table_h2_offset.dat',
NRHO=541,NT=201,NX=6,LOGRHOMIN=-12.0,LOGRHOMAX=15.0,LOGTMIN=3.0,LOGTMAX=13.0,XMIN=0.0,XMAX=0.723):
    
  r1 = h5rprof(i1,path=path,
  path_to_grids=path_to_grids,data_path=data_path,helm_table=helm_table,pig_table=pig_table,
  NRHO=NRHO,NT=NT,NX=NX,LOGRHOMIN=LOGRHOMIN,LOGRHOMAX=LOGRHOMAX,LOGTMIN=LOGTMIN,LOGTMAX=LOGTMAX,XMIN=XMIN,XMAX=XMAX)

  r2 = h5rprof(i2,path=path,
  path_to_grids=path_to_grids,data_path=data_path,helm_table=helm_table,pig_table=pig_table,
  NRHO=NRHO,NT=NT,NX=NX,LOGRHOMIN=LOGRHOMIN,LOGRHOMAX=LOGRHOMAX,LOGTMIN=LOGTMIN,LOGTMAX=LOGTMAX,XMIN=XMIN,XMAX=XMAX)
              
  dd = {}
  dd['t1'] = r1.time
  dd['t2'] = r2.time

  for key in r1.dd.keys():
   dd[key] = 0.0

  cnt = 0
  for i in range(i1,i2+1,delta):
 
    rpr = h5rprof(i,path=path,
    path_to_grids=path_to_grids,data_path=data_path,helm_table=helm_table,pig_table=pig_table,
    NRHO=NRHO,NT=NT,NX=NX,LOGRHOMIN=LOGRHOMIN,LOGRHOMAX=LOGRHOMAX,LOGTMIN=LOGTMIN,LOGTMAX=LOGTMAX,XMIN=XMIN,XMAX=XMAX)
              
    for key in r1.dd.keys():
     dd[key] += rpr.dd[key]

    cnt += 1
  
  for key in r1.dd.keys():
   dd[key] /= cnt

  dd['r'] = rpr.r
  dd['area'] = rpr.area

  nas = r2.nas
  nr = r2.nr
  geometry = r2.grid0.geometry 
  use_internal_boundaries = r2.grid0.use_internal_boundaries

  #-------------------------------------------#
  #time derivatives 

  eint_tildep = r2.dd['rho_eint']/dd['rho']
  ekin_tildep = r2.dd['rho_ekin']/dd['rho']
  etot_tildep = r2.dd['rho_etot']/dd['rho']
  s_tildep = r2.dd['rho_s']/dd['rho']
  emagp = r2.dd['emag']

  try:
   X_tildep = np.zeros((nas,nr))
   for i in range(nas):
    X_tildep[i] = r2.dd['rho_X'][i]/dd['rho']
  except:
    dummy = 1

  eint_tildem = r1.dd['rho_eint']/dd['rho']
  ekin_tildem = r1.dd['rho_ekin']/dd['rho']
  etot_tildem = r1.dd['rho_etot']/dd['rho']
  s_tildem = r1.dd['rho_s']/dd['rho']
  emagm = r1.dd['emag']

  try:
   X_tildem = np.zeros((nas,nr))
   for i in range(nas):
    X_tildem[i] = r1.dd['rho_X'][i]/dd['rho']
  except:
    dummy = 1

  dd['d_eint_tilde_dt'] = (eint_tildep-eint_tildem)/(dd['t2']-dd['t1'])
  dd['d_ekin_tilde_dt'] = (ekin_tildep-ekin_tildem)/(dd['t2']-dd['t1'])
  dd['d_etot_tilde_dt'] = (etot_tildep-etot_tildem)/(dd['t2']-dd['t1'])
  dd['d_s_tilde_dt'] = (s_tildep-s_tildem)/(dd['t2']-dd['t1'])
  dd['d_emag_dt'] = (emagp-emagm)/(dd['t2']-dd['t1'])

  try:
   dd['d_X_tilde_dt'] = np.zeros((nas,nr))
   for i in range(nas):
    dd['d_X_tilde_dt'][i] = (X_tildep[i]-X_tildem[i])/(dd['t2']-dd['t1'])
  except:
   dd['d_X_tilde_dt'] = 0.0
 
  #-------------------------------------------#

  dd['vr_tilde'] = dd['rho_vr']/dd['rho']
  dd['eint_tilde'] = dd['rho_eint']/dd['rho']
  dd['ekin_tilde'] = dd['rho_ekin']/dd['rho']
  dd['etot_tilde'] = dd['rho_etot']/dd['rho']
  dd['s_tilde'] = dd['rho_s']/dd['rho']
  dd['h_tilde'] = dd['rho_h']/dd['rho']
 
  try:
   dd['X_tilde'] = np.zeros((nas,nr))
   for i in range(nas):
    dd['X_tilde'][i] = dd['rho_X'][i]/dd['rho']
  except:
   dd['X_tilde'] = 0.0

  dd['eint_vr_tilde'] = dd['rho_eint_vr']/dd['rho']
  dd['ekin_vr_tilde'] = dd['rho_ekin_vr']/dd['rho']
  dd['h_vr_tilde'] = dd['rho_h_vr']/dd['rho']
  dd['s_vr_tilde'] = dd['rho_s_vr']/dd['rho']

  #-------------------------------------------#
  #continuity equation

  dd['vr_tilde_d_rho_bar_dr'] = dd['vr_tilde']*np.gradient(dd['rho'],dd['r'])
  dd['rho_bar_gradr_vr_tilde'] = dd['rho']*gradr(dd['r'],dd['vr_tilde'],geometry,use_internal_boundaries)

  #-------------------------------------------#
  #internal energy equation

  dd['vr_tilde_d_eint_tilde_dr'] = dd['vr_tilde']*np.gradient(dd['eint_tilde'],dd['r'])
  dd['eintpp_vrpp_tilde'] = dd['eint_vr_tilde']-dd['eint_tilde']*dd['vr_tilde']
  dd['gradr_rho_bar_eintpp_vrpp_tilde'] = gradr(dd['r'],dd['rho']*dd['eintpp_vrpp_tilde'],geometry,use_internal_boundaries)
  dd['gradr_vr_bar'] = gradr(dd['r'],dd['vr'],geometry,use_internal_boundaries)
  dd['P_bar_gradr_vr_bar'] = dd['P']*dd['gradr_vr_bar']
  dd['Pp_div_velp_bar'] = dd['P_div_vel']-dd['P']*dd['div_vel']
  try:
   dd['gradr_Kth_dTdr_bar'] = gradr(dd['r'],dd['Kth_dTdr'],geometry,use_internal_boundaries)
   dd['Kthp_dTdrp_bar'] = dd['Kth_dTdr']-dd['Kth']*dd['dTdr']
   dd['gradr_Kthp_dTdrp_bar'] = gradr(dd['r'],dd['Kth_dTdr'],geometry,use_internal_boundaries)
  except:
   dd['gradr_Kth_dTdr_bar'] = 0.0
   dd['Kthp_dTdrp_bar'] = 0.0
   dd['gradr_Kthp_dTdrp_bar'] = 0.0

  #-------------------------------------------#
  #kinetic energy equation

  dd['vr_tilde_d_ekin_tilde_dr'] = dd['vr_tilde']*np.gradient(dd['ekin_tilde'],dd['r'])
  dd['ekinpp_vrpp_tilde'] = dd['ekin_vr_tilde']-dd['ekin_tilde']*dd['vr_tilde']
  dd['gradr_rho_bar_ekinpp_vrpp_tilde'] = gradr(dd['r'],dd['rho']*dd['ekinpp_vrpp_tilde'],geometry,use_internal_boundaries)
  dd['Pp_vrp_bar'] = dd['P_vr']-dd['P']*dd['vr']
  dd['gradr_Pp_vrp_bar'] = gradr(dd['r'],dd['Pp_vrp_bar'],geometry,use_internal_boundaries)
  dd['rhop_g_velp_bar'] = dd['rho_vel_dot_grav']-dd['rho']*dd['vel_dot_grav']

  #-------------------------------------------#
  #total energy equation

  dd['vr_tilde_d_etot_tilde_dr'] = dd['vr_tilde']*np.gradient(dd['etot_tilde'],dd['r'])
  dd['hpp_vrpp_tilde'] = dd['h_vr_tilde']-dd['h_tilde']*dd['vr_tilde']
  dd['gradr_rho_bar_hpp_vrpp_tilde'] = gradr(dd['r'],dd['rho']*dd['hpp_vrpp_tilde'],geometry,use_internal_boundaries)
  dd['P_bar_vr_tilde'] = dd['P']*dd['vr_tilde']
  dd['gradr_P_bar_vr_tilde'] = gradr(dd['r'],dd['P_bar_vr_tilde'],geometry,use_internal_boundaries)
  dd['gradr_fpoy_bar'] = gradr(dd['r'],dd['fpoy'],geometry,use_internal_boundaries)

  #-------------------------------------------#
  #entropy equation

  dd['vr_tilde_d_s_tilde_dr'] = dd['vr_tilde']*np.gradient(dd['s_tilde'],dd['r'])
  dd['spp_vrpp_tilde'] = dd['s_vr_tilde']-dd['s_tilde']*dd['vr_tilde']
  dd['gradr_rho_bar_spp_vrpp_tilde'] = gradr(dd['r'],dd['rho']*dd['spp_vrpp_tilde'],geometry,use_internal_boundaries)
  dd['edot_iT_bar'] = dd['edot']*dd['inv_T']

  #-------------------------------------------#
  #species fluxes and variance

  try:
   dd['vr_tilde_d_X_tilde_dr'] = np.zeros((nas,nr))
   dd['Xpp_vrpp_tilde'] = np.zeros((nas,nr))
   dd['rho_bar_Xpp_vrpp_tilde'] = np.zeros((nas,nr))
   dd['Xpp_Xpp_tilde'] = np.zeros((nas,nr))
   for i in range(nas):
    dd['vr_tilde_d_X_tilde_dr'][i] = dd['vr_tilde']*np.gradient(dd['X_tilde'][i],dd['r'])
    dd['Xpp_vrpp_tilde'][i] = dd['rho_X'][i]/dd['rho']-dd['X_tilde'][i]*dd['vr_tilde'][i]
    dd['rho_bar_Xpp_vrpp_tilde'][i] = dd['rho']*dd['Xpp_vrpp_tilde'][i]
    dd['Xpp_Xpp_tilde'][i] = dd['rho_X_X'][i]/dd['rho']-dd['X_tilde'][i]**2
  except:
   dd['vr_tilde_d_X_tilde_dr'] = 0.0
   dd['Xpp_vrpp_tilde'] = 0.0
   dd['rho_bar_Xpp_vrpp_tilde'] = 0.0
   dd['Xpp_Xpp_tilde'] = 0.0

  #-------------------------------------------#
  #magnetic energy equation

  dd['gradr_emag_vr_bar'] = gradr(dd['r'],dd['emag_vr'],geometry,use_internal_boundaries)
  
  #-------------------------------------------#

  dd['vrpp_vrpp_tilde'] = dd['rho_vr_vr']/dd['rho']-dd['vr_tilde']**2
  dd['vt1pp_vt1pp_tilde'] = dd['rho_vt1_vt1']/dd['rho']-dd['rho_vt1']**2/dd['rho']**2
  dd['vt2pp_vt2pp_tilde'] = dd['rho_vt2_vt2']/dd['rho']-dd['rho_vt2']**2/dd['rho']**2

  dd['rhop_vrp'] = dd['rho_vr']-dd['rho']*dd['vr']
  dd['Tp_vrp'] = dd['T_vr']-dd['T']*dd['vr']
  dd['abarp_vrp'] = dd['abar_vr']-dd['abar']*dd['vr']
  dd['zbarp_vrp'] = dd['zbar_vr']-dd['zbar']*dd['vr']

  dd['rhop_rms'] = np.sqrt(dd['rho_rho']-dd['rho']**2)
  dd['Pp_rms']   = np.sqrt(dd['P_P']-dd['P']**2)
  dd['Tp_rms']   = np.sqrt(dd['T_T']-dd['T']**2)
  dd['sp_rms']   = np.sqrt(dd['s_s']-dd['s']**2)

  #-------------------------------------------#

  if(filename!=None):
   np.savez(filename,dd=dd)

  return dd

def gradr(r,q,geometry,use_internal_boundaries):

   if(geometry!='cartesian'):
    if(geometry=='2d-polar'):
     gradr_q = np.gradient(r*q,r)/r
    elif(pg.geometry=='2d-spherical'):
     gradr_q = np.gradient(r*r*q,r)/(r*r)
    elif(geometry=='3d-spherical-3d'):
     gradr_q = np.gradient(r*r*q,r)/(r*r)
   elif(geometry=='cartesian' and use_internal_boundaries=='true'):
     if(sdims==2):
      gradr_q = np.gradient(r*q,r)/r
     if(sdims==3):
      gradr_q = np.gradient(r*r*q,r)/(r*r)
   else:
      gradr_q = np.gradient(q,r)

   return gradr_q

#######################################################################################
# h5plane class
#######################################################################################

def plane_list(path=""):

   filelist = glob.glob(os.path.join(path,'*.h5'))
   files = []

   for file in filelist:
     f = os.path.basename(file)
     m = re.search('planes_n([0-9]{5,})\\.(h5)$', f)
     if m:
       files.append((int(m.group(1)), f))

   files.sort(key=lambda x: x[0])

   return files

class h5plane:

    def __init__(self,filename,path='./planes',path_to_grids='./grids',mode='i',data_path=data,helm_table='helm_table_timmes_x2.dat',pig_table='401x401_pig_table_h2_offset.dat',
    NRHO=541,NT=201,NX=6,LOGRHOMIN=-12.0,LOGRHOMAX=15.0,LOGTMIN=3.0,LOGTMAX=13.0,XMIN=0.0,XMAX=0.723):
        if(mode=='n'):
            filename = os.path.join(path, 'planes_n{:05}.h5'.format(filename))
        elif(mode=='i'):
            filename = plane_list(path=path)[filename][1]
        else:
          raise ValueError('Unknown mode' + str(mode),': mode must be n or i')

        filename = os.path.join(path, filename)
        self.grid = h5py.File(filename,"r")['grid']

        self.time = self.grid['time'][()]
        self.step = self.grid['step'][()]
        self.dt = self.grid['dt'][()]

        self.nplanes_x1 = self.grid['nplanes_x1'][()]
        self.nplanes_x2 = self.grid['nplanes_x2'][()]
        self.nplanes_x3 = self.grid['nplanes_x3'][()]

        self.planes = {}
        self.planes['x1'] = {}
        self.planes['x2'] = {}
        self.planes['x3'] = {}

        self.planes['x1']['coords'] = []
        self.planes['x1']['prim'] = []
        self.planes['x1']['temp'] = []
        self.planes['x1']['bfield'] = []

        self.planes['x2']['coords'] = []
        self.planes['x2']['prim'] = []
        self.planes['x2']['temp'] = []
        self.planes['x2']['bfield'] = []

        self.planes['x3']['coords'] = []
        self.planes['x3']['prim'] = []
        self.planes['x3']['temp'] = []
        self.planes['x3']['bfield'] = []

        try:
         self.planes_x1_index = np.array(self.grid['planes_x1_index'][()])
        except:
         self.planes_x1_index = None

        try:
         self.planes_x2_index = np.array(self.grid['planes_x2_index'][()])
        except:
         self.planes_x2_index = None

        try:
         self.planes_x3_index = np.array(self.grid['planes_x3_index'][()])
        except:
         self.planes_x3_index = None

        #x1-slices
        for ip in range(self.nplanes_x1):
         self.planes['x1']['prim'].append(self.grid['prim_x1_n{:05d}'.format(ip+1)][()])
         self.planes['x1']['temp'].append(self.grid['temp_x1_n{:05d}'.format(ip+1)][()])
         try:
          self.planes['x1']['bfield'].append(self.grid['bfield_x1_n{:05d}'.format(ip+1)][()])
         except:
          dummy = 0

        #x2-slices
        for ip in range(self.nplanes_x2):
         self.planes['x2']['prim'].append(self.grid['prim_x2_n{:05d}'.format(ip+1)][()])
         self.planes['x2']['temp'].append(self.grid['temp_x2_n{:05d}'.format(ip+1)][()])
         try:
          self.planes['x2']['bfield'].append(self.grid['bfield_x2_n{:05d}'.format(ip+1)][()])
         except:
          dummy = 0

        #x3-slices
        for ip in range(self.nplanes_x3):
         self.planes['x3']['prim'].append(self.grid['prim_x3_n{:05d}'.format(ip+1)][()])
         self.planes['x3']['temp'].append(self.grid['temp_x3_n{:05d}'.format(ip+1)][()])
         try:
          self.planes['x3']['bfield'].append(self.grid['bfield_x3_n{:05d}'.format(ip+1)][()])
         except:
          dummy = 0

        self.eos_evaluated = False
 
        self.grid0 = h5grid(0,path=path_to_grids,data_path=data_path,helm_table=helm_table,pig_table=pig_table,NRHO=NRHO,NT=NT,NX=NX,LOGRHOMIN=LOGRHOMIN,LOGRHOMAX=LOGRHOMAX,LOGTMIN=LOGTMIN,LOGTMAX=LOGTMAX,XMIN=XMIN,XMAX=XMAX)

        try:

         filename = os.path.join(path, 'planes_n{:05}.h5'.format(0))
         self.plane0 = h5py.File(filename,"r")['grid']

         #coords
         #x1-slices
         for ip in range(self.nplanes_x1):
          self.planes['x1']['coords'].append(self.plane0['coords_x1_n{:05d}'.format(ip+1)][()])

         #x2-slices
         for ip in range(self.nplanes_x2):
          self.planes['x2']['coords'].append(self.plane0['coords_x2_n{:05d}'.format(ip+1)][()])

         #x3-slices
         for ip in range(self.nplanes_x3):
          self.planes['x3']['coords'].append(self.plane0['coords_x3_n{:05d}'.format(ip+1)][()])

        except:

         dummy = 1

    def coords(self,ix=-1,iy=-1,iz=-1):

     try:

      self.ix = ix
      self.iy = iy
      self.iz = iz
      if(ix>=0):
       ik = np.where((self.planes_x1_index-1)==ix)[0][0]
       return self.planes['x1']['coords'][ik].transpose(2,1,0)
      if(iy>=0):
       ik = np.where((self.planes_x2_index-1)==iy)[0][0]
       return self.planes['x2']['coords'][ik].transpose(2,1,0)
      if(iz>=0):
       ik = np.where((self.planes_x3_index-1)==iz)[0][0]
       return self.planes['x3']['coords'][ik].transpose(2,1,0)

     except:

       print('coordinates not available in this plane')

    def prim(self,ix=-1,iy=-1,iz=-1):
     self.ix = ix
     self.iy = iy
     self.iz = iz
     if(ix>=0):
      ik = np.where((self.planes_x1_index-1)==ix)[0][0]
      return self.planes['x1']['prim'][ik].transpose(2,1,0)
     if(iy>=0):
      ik = np.where((self.planes_x2_index-1)==iy)[0][0]
      return self.planes['x2']['prim'][ik].transpose(2,1,0)
     if(iz>=0):
      ik = np.where((self.planes_x3_index-1)==iz)[0][0]
      return self.planes['x3']['prim'][ik].transpose(2,1,0)

    def bfield(self,ix=-1,iy=-1,iz=-1):
     self.ix = ix
     self.iy = iy
     self.iz = iz
     if(ix>=0):
      ik = np.where((self.planes_x1_index-1)==ix)[0][0]
      return self.planes['x1']['bfield'][ik].transpose(2,1,0)
     if(iy>=0):
      ik = np.where((self.planes_x2_index-1)==iy)[0][0]
      return self.planes['x2']['bfield'][ik].transpose(2,1,0)
     if(iz>=0):
      ik = np.where((self.planes_x3_index-1)==iz)[0][0]
      return self.planes['x3']['bfield'][ik].transpose(2,1,0)

    def T(self,ix=-1,iy=-1,iz=-1):
     self.ix = ix
     self.iy = iy
     self.iz = iz
     if(ix>=0):
      ik = np.where((self.planes_x1_index-1)==ix)[0][0]
      return self.planes['x1']['temp'][ik].transpose(1,0)
     if(iy>=0):
      ik = np.where((self.planes_x2_index-1)==iy)[0][0]
      return self.planes['x2']['temp'][ik].transpose(1,0)
     if(iz>=0):
      ik = np.where((self.planes_x3_index-1)==iz)[0][0]
      return self.planes['x3']['temp'][ik].transpose(1,0)

    def rho(self,ix=-1,iy=-1,iz=-1):
      return self.prim(ix=ix,iy=iy,iz=iz)[self.grid0.i_rho]

    def vel(self,ix=-1,iy=-1,iz=-1):
      return self.prim(ix=ix,iy=iy,iz=iz)[self.grid0.i_vx1:self.grid0.i_vx3+1]
 
    def mom(self,ix=-1,iy=-1,iz=-1):
        return self.rho(ix=ix,iy=iy,iz=iz)*self.vel(ix=ix,iy=iy,iz=iz)

    def abs_vel(self,ix=-1,iy=-1,iz=-1):
        return np.sqrt(np.sum(self.vel(ix=ix,iy=iy,iz=iz)**2,axis=0))
 
    def vr(self,ix=-1,iy=-1,iz=-1):

      vel = self.vel(ix=ix,iy=iy,iz=iz)

      try:

       coords = self.coords(ix=ix,iy=iy,iz=iz)

       if(self.grid0.geometry!='cartesian'):
        vr = vel[0]
       elif(self.grid0.geometry=='cartesian') and (self.grid0.use_internal_boundaries=='true'):
        if(self.grid0.sdims==2):
         r = np.sqrt(coords[0]**2+coords[1]**2)
        else:
         r = np.sqrt(coords[0]**2+coords[1]**2+coords[2]**2)
        if(self.grid0.sdims==2):
          vr = (coords[0]*vel[0]+coords[1]*vel[1])/r
        if(self.grid0.sdims==3):
          vr = (coords[0]*vel[0]+coords[1]*vel[1]+coords[2]*vel[2])/r
       else:
        vr = vel[1]

      except:

       coords = self.grid0.coords(ix=ix,iy=iy,iz=iz)

       shape_plane = vel[0].shape
       shape_grid = coords[0].shape

       if(shape_plane!=shape_grid):
        coords = zoom(coords, zoom=2, order=1) 

       if(self.grid0.geometry!='cartesian'):
        vr = vel[0]
       elif(self.grid0.geometry=='cartesian') and (self.grid0.use_internal_boundaries=='true'):
        r = self.grid0.r(ix=ix,iy=iy,iz=iz)
        if(shape_plane!=shape_grid):
         r = zoom(r, zoom=2, order=1) 
        if(self.grid0.sdims==2):
          vr = (coords[0]*vel[0]+coords[1]*vel[1])/r
        if(self.grid0.sdims==3):
          vr = (coords[0]*vel[0]+coords[1]*vel[1]+coords[2]*vel[2])/r
       else:
        vr = vel[1]

      return vr
 
    def vh(self,ix=-1,iy=-1,iz=-1):

     vr = self.vr(ix=ix,iy=iy,iz=iz)
     vabs = self.abs_vel(ix=ix,iy=iy,iz=iz)
     return np.sqrt(vabs*vabs-vr*vr)

    def P(self,ix=-1,iy=-1,iz=-1):
      return self.prim(ix=ix,iy=iy,iz=iz)[self.grid0.i_p]

    def asc(self,ix=-1,iy=-1,iz=-1):
      return self.prim(ix=ix,iy=iy,iz=iz)[self.grid0.i_as1:]

    def X_species(self,ix=-1,iy=-1,iz=-1):
      return self.prim(ix=ix,iy=iy,iz=iz)[self.grid0.i_X1:self.grid0.i_X1+self.grid0.nspecies]

    def ye(self,ix=-1,iy=-1,iz=-1):

        if(self.grid0.advect_yeiabar=='true'):
         return self.prim(ix=ix,iy=iy,iz=iz)[self.grid0.i_ye]
        elif(self.grid0.advect_species=='true'):
          X = self.X_species(ix=ix,iy=iy,iz=iz)
          ye = 0.0
          for i in range(self.grid0.nspecies):
            ye += X[i]*self.grid0.Z[i]/self.grid0.A[i]
          return ye
        else:
          if(self.grid0.use_pig=='true'):
           return np.ones_like(self.rho(ix=ix,iy=iy,iz=iz))
          else:
           return np.ones_like(self.rho(ix=ix,iy=iy,iz=iz))*0.5

    def abar(self,ix=-1,iy=-1,iz=-1):

        if(self.grid0.advect_yeiabar=='true'):
         return 1.0/self.prim(ix=ix,iy=iy,iz=iz)[self.grid0.i_iabar]
        elif(self.grid0.advect_species=='true'):
          X = self.X_species(ix=ix,iy=iy,iz=iz)
          iabar = 0.0
          for i in range(self.grid0.nspecies):
            iabar += X[i]/self.grid0.A[i]
          return 1.0/iabar
        else:
          if(self.grid0.use_pig=='true'):
           return np.ones_like(self.rho(ix=ix,iy=iy,iz=iz))
          elif(self.grid0.use_pig_xvar=='true'):
           return self.asc(ix=ix,iy=iy,iz=iz)[0]
          else:
           return np.ones_like(self.rho(ix=ix,iy=iy,iz=iz))*(self.grid0.mub/(1.0-self.grid0.mub/2.0))

    def zbar(self,ix=-1,iy=-1,iz=-1):

        abar = self.abar(ix=ix,iy=iy,iz=iz) 
        ye = self.ye(ix=ix,iy=iy,iz=iz)
        return ye*abar
    
    def mu(self,ix=-1,iy=-1,iz=-1):

        if(self.grid0.use_pig=='true' or self.grid0.use_pig_xvar=='true'):
         rho = self.rho(ix=ix,iy=iy,iz=iz)
         T = self.T(ix=ix,iy=iy,iz=iz)
         P = self.P(ix=ix,iy=iy,iz=iz)
         mu = (rho*CONST_RGAS*T)/(P-CONST_RAD*T**4/3.0)
        else:
         abar = self.abar(ix=ix,iy=iy,iz=iz)
         zbar = self.zbar(ix=ix,iy=iy,iz=iz)
         mu = abar/(zbar+1.0)
        return mu

    def emag(self,ix=-1,iy=-1,iz=-1):
        return 0.5*np.sum(self.bfield(ix=ix,iy=iy,iz=iz)**2,axis=0)
 
    def abs_bfield(self,ix=-1,iy=-1,iz=-1):
        return np.sqrt(2.0*self.emag(ix=ix,iy=iy,iz=iz))
  
    def br(self,ix=-1,iy=-1,iz=-1):

      b = self.bfield(ix=ix,iy=iy,iz=iz)
 
      try:

       coords = self.coords(ix=ix,iy=iy,iz=iz)

       if(self.grid0.geometry!='cartesian'):
        br = b[0]
       elif(self.grid0.geometry=='cartesian') and (self.grid0.use_internal_boundaries=='true'):
        if(self.grid0.sdims==2):
         r = np.sqrt(coords[0]**2+coords[1]**2)
        else:
         r = np.sqrt(coords[0]**2+coords[1]**2+coords[2]**2)
        if(self.grid0.sdims==2):
          br = (coords[0]*b[0]+coords[1]*b[1])/r
        if(self.grid0.sdims==3):
          br = (coords[0]*b[0]+coords[1]*b[1]+coords[2]*b[2])/r
       else:
        br = b[1]
 
      except:
 
       coords = self.grid0.coords(ix=ix,iy=iy,iz=iz)

       shape_plane = b[0].shape
       shape_grid = coords[0].shape

       if(shape_plane!=shape_grid):
        coords = zoom(coords, zoom=2, order=1) 

       if(self.grid0.geometry!='cartesian'):
        br = b[0]
       elif(self.grid0.geometry=='cartesian') and (self.grid0.use_internal_boundaries=='true'):
        r = self.grid0.r(ix=ix,iy=iy,iz=iz)
        if(shape_plane!=shape_grid):
         r = zoom(r, zoom=2, order=1) 
        if(self.grid0.sdims==2):
          br = (coords[0]*b[0]+coords[1]*b[1])/r
        if(self.grid0.sdims==3):
          br = (coords[0]*b[0]+coords[1]*b[1]+coords[2]*b[2])/r
       else:
        br = b[1]

      return br
 
    def bh(self,ix=-1,iy=-1,iz=-1):

     br = self.br(ix=ix,iy=iy,iz=iz)
     babs = self.abs_bfield(ix=ix,iy=iy,iz=iz)
     return np.sqrt(babs*babs-br*br)

    def eint(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
         self.eos_evaluated = True

        return self.full[id_E]

    def enthalpy(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        eint = self.eint(ix=ix,iy=iy,iz=iz)
        P = self.P(ix=ix,iy=iy,iz=iz)
        return rho*eint+P

    def ekin(self,ix=-1,iy=-1,iz=-1):

        vel = self.vel(ix=ix,iy=iy,iz=iz)
        rho = self.rho(ix=ix,iy=iy,iz=iz)

        return 0.5*rho*np.sum(vel**2,axis=0)

    def sound(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
         self.eos_evaluated = True

        return self.full[id_sound]

    def mach(self,ix=-1,iy=-1,iz=-1):
        return self.abs_vel(ix=ix,iy=iy,iz=iz)/self.sound(ix=ix,iy=iy,iz=iz)

    def mach_vec(self,ix=-1,iy=-1,iz=-1):
        return self.vel(ix=ix,iy=iy,iz=iz)/self.sound(ix=ix,iy=iy,iz=iz)

    def cp(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
         self.eos_evaluated = True

        return self.full[id_cp]

    def cv(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
         self.eos_evaluated = True

        return self.full[id_cv]

    def nabla_ad(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
         self.eos_evaluated = True

        return self.full[id_nabla_ad]

    def s(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
         self.eos_evaluated = True

        return self.full[id_s]

    def delta(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
         self.eos_evaluated = True

        return self.full[id_delta]

    def phi(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
         self.eos_evaluated = True

        return self.full[id_phi]

    def gamma1(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
         self.eos_evaluated = True

        return self.full[id_gam1]

    def gamma2(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
         self.eos_evaluated = True

        return self.full[id_gam2]

    def gamma3(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.grid0.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.grid0.gamma_gas,eos_mode=self.grid0.eos_mode)
         self.eos_evaluated = True

        return self.full[id_gam3]

    def planeshow(self,out,ichx=ichx_g,ichy=ichy_g, \
    figdpi=500,figname=None, \
    x_lbl=None,y_lbl=None, \
    cb_lbl='',cb_pad=0.05,cb_size=cb_size_g,cb_pos='right', \
    time_in_days=True,coords_in_Rsun=True, \
    Rstar=-1, \
    showfig=True, \
    use_latex=False, \
    fontsize=fontsize, \
    **kwargs):

     label_fontsize = 1.1*fontsize
     legend_fontsize = 0.9*fontsize
     rcParams['font.size'] = fontsize
     rcParams['axes.titlesize'] = label_fontsize
     rcParams['axes.labelsize'] = label_fontsize
     rcParams['legend.fontsize'] = legend_fontsize
     rcParams["legend.labelspacing"] = 0.4
     rcParams['xtick.labelsize'] = fontsize
     rcParams['ytick.labelsize'] = fontsize
     rcParams['legend.frameon'] = True
     rcParams['legend.facecolor'] = 'white'
     rcParams['legend.framealpha'] = 0.8
     rcParams['legend.fancybox'] = True
     rcParams['legend.edgecolor'] = 'lightgray'
     rcParams['lines.linewidth'] = 1.
     rc('text', usetex=use_latex)
     rc('text.latex', preamble=r'\usepackage{txfonts}'+ r'\usepackage{bm}'+ r'\newcommand{\mach}[0]{\mathcal{M}}')

     if(showfig):
      ion()
     else:
      ioff()

     fig, axs = subplots(figsize=(ichx,ichy))

     try:
      coords = np.copy(self.coords(ix=self.ix,iy=self.iy,iz=self.iz))
     except:
      coords = np.copy(self.grid0.coords(ix=self.ix,iy=self.iy,iz=self.iz))

     if(self.grid0.geometry=='cartesian'):
      if(self.ix>=0):
       x = coords[1]
       y = coords[2]
       xlbl = r'$y$'
       ylbl = r'$z$'
      if(self.iy>=0):
       x = coords[0]
       y = coords[2]
       xlbl = r'$x$'
       ylbl = r'$z$'
     if(self.iz>=0):
       x = coords[0]
       y = coords[1]
       xlbl = r'$x$'
       ylbl = r'$y$'

     if(self.grid0.geometry=='2d-polar' or self.grid0.geometry=='2d-spherical'):
       x = coords[0]
       y = coords[1]
       xlbl = r'$x$'
       ylbl = r'$y$'

     if(self.grid0.geometry=='2d-cylindrical'):
       x = coords[0]
       y = coords[1]
       xlbl = r'$x$'
       ylbl = r'$z$'

     if(self.grid0.geometry=='3d-spherical'):
      if(self.ix>=0):
       x = coords[0]
       y = coords[1]
       xlbl = r'$x$'
       ylbl = r'$y$'
      if(self.iy>=0):
       x = coords[1]
       y = coords[0]
       xlbl = r'$y$'
       ylbl = r'$x$'
      if(self.iz>=0):
       x = np.sqrt(coords[0]**2+coords[1]**2)
       y = coords[2]
       xlbl = r'$\sqrt{x^2+y^2}$'
       ylbl = r'$z$'
     if(coords_in_Rsun):
      x /= CONST_RSUN
      y /= CONST_RSUN
      xlbl+=r'$\ [\mathrm{R}_\odot]$'
      ylbl+=r'$\ [\mathrm{R}_\odot]$'
     else:
      if(Rstar>0):
       x /= Rstar
       y /= Rstar
       xlbl+=r'$\ [\mathrm{R}_\star]$'
       ylbl+=r'$\ [\mathrm{R}_\star]$'
      else:
       xlbl+=r'$\ [\mathrm{cm}]$'
       ylbl+=r'$\ [\mathrm{cm}]$'

     shape_plane = out.shape
     shape_grid = x.shape

     if(shape_plane!=shape_grid):
      x = zoom(x, zoom=2, order=1) 
      y = zoom(y, zoom=2, order=1)

     im = axs.pcolormesh(x,y,out,shading='nearest',**kwargs)
     axs.axes.set_aspect('equal')
   
     if(x_lbl==None):
      x_lbl = xlbl
     if(y_lbl==None):
      y_lbl = ylbl

     axs.set_xlabel(x_lbl)
     axs.set_ylabel(y_lbl)

     if(time_in_days):
       axs.set_title(r'$t=%.3f\ [\mathrm{d}]$'%(self.time/86400.0))
     else:
      axs.set_title(r'$t=%.3f\ [\mathrm{s}]$'%(self.time))

     divider = make_axes_locatable(axs)
     cax = divider.append_axes(cb_pos,size=cb_size,pad=cb_pad)

     if(cb_pos=='left' or cb_pos=='right'):
      orientation='vertical'
     else:
      orientation='horizontal'

     cb = fig.colorbar(im,cax=cax,label=cb_lbl,orientation=orientation)

     if(figname!=None):
      savefig(figname,dpi=figdpi)

     if(showfig):
      show()
     else:
      close()

     rc('text', usetex=False)

     return fig,axs
  
#######################################################################################
# h5rays class
#######################################################################################

def ray_list(path=""):

   filelist = glob.glob(os.path.join(path,'*.h5'))
   files = []

   for file in filelist:
     f = os.path.basename(file)
     m = re.search('rays_n([0-9]{5,})\\.(h5)$', f)
     if m:
       files.append((int(m.group(1)), f))

   files.sort(key=lambda x: x[0])

   return files

class h5rays:

    def __init__(self,filename,path='./rays',mode='i'):
        if(mode=='n'):
            filename = os.path.join(path, 'rays_n{:05}.h5'.format(filename))
        elif(mode=='i'):
            filename = ray_list(path=path)[filename][1]
        else:
          raise ValueError('Unknown mode' + str(mode),': mode must be n or i')

        filename = os.path.join(path, filename)
        self.grid = h5py.File(filename,"r")['grid']
        
        path0 = os.path.join(path, 'rays_n{:05}.h5'.format(0))
        f0 = h5py.File(path0,"r")
        self.grid0 = f0['grid']

        self.gamma_gas = self.grid0['gamma_ad'][()]
        self.mub = self.grid0['mu'][()]
        self.x1l = self.grid0['x1l'][()]
        self.x1u = self.grid0['x1u'][()]
        self.x2l = self.grid0['x2l'][()]
        self.x2u = self.grid0['x2u'][()]
        self.x3l = self.grid0['x3l'][()]
        self.x3u = self.grid0['x3u'][()]
        self.sdims = self.grid0['sdims'][()]
        self.nx1 = self.grid0['nx1'][()]
        self.nx2 = self.grid0['nx2'][()]
        self.nx3 = self.grid0['nx3'][()]
        self.nvars = self.grid0['nvars'][()]

        self.use_mhd = self.grid0.attrs['use_mhd'].decode('ASCII')

        self.i_rho = 0
        self.i_vx1 = 1
        self.i_vx2 = 2
        if(self.sdims==3):
         self.i_vx3 = 3
        else:
         self.i_vx3 = 2
        self.i_p = self.i_vx3 + 1
        self.i_as1 = self.i_p + 1
        self.i_T = self.nvars

        if(self.use_mhd=='true'):
         if(self.sdims==3):
          self.i_bx1 = self.nvars + 1
          self.i_bx2 = self.i_bx1 + 1
          self.i_bx3 = self.i_bx2 + 1
         else:
          self.i_bx1 = self.nvars + 1
          self.i_bx2 = self.i_bx1 + 1
          self.i_bx3 = self.i_bx2 

        self.time = self.grid['time'][()]
        self.dt = self.grid['dt'][()]
        self.step = self.grid['step'][()]

    def coords(self):
        return self.vec4d(self.grid['rays'])[-self.sdims:]
 
    def r(self):
        return np.sqrt(np.sum(self.coords()**2,axis=0))

    def rho(self,conv=False):
        if(conv):
         return self.vec4d(self.grid['rays_conv'])[self.i_rho] 
        else:
         return self.vec4d(self.grid['rays'])[self.i_rho]
    
    def P(self,conv=False):
        if(conv):
         return self.vec4d(self.grid['rays_conv'])[self.i_p]
        else:
         return self.vec4d(self.grid['rays'])[self.i_p]

    def T(self,conv=False):
        if(conv):
         return self.vec4d(self.grid['rays_conv'])[self.i_T]
        else:
         return self.vec4d(self.grid['rays'])[self.i_T]

    def vel(self,conv=False):
        if(conv):
         return self.vec4d(self.grid['rays_conv'])[self.i_vx1:self.i_vx3+1]
        else:
         return self.vec4d(self.grid['rays'])[self.i_vx1:self.i_vx3+1]

    def vr(self,conv=False):
        return self.vel(conv=conv)[0]
     
    def vh(self,conv=False):
        return np.sqrt(np.sum(self.vel(conv=conv)**2,axis=0)-self.vr(conv=conv)**2)
 
    def bfield(self,conv=False):
        if(conv):
         return self.vec4d(self.grid['rays_conv'])[self.i_bx1:self.i_bx3+1]
        else:
         return self.vec4d(self.grid['rays'])[self.i_bx1:self.i_bx3+1]

    def br(self,conv=False):
        return self.bfield(conv=conv)[0]
     
    def bh(self,conv=False):
        return np.sqrt(np.sum(self.bfield(conv=conv)**2,axis=0)-self.br(conv=conv)**2)
 
    def vec4d(self,vec):

        tmp = vec[:,:,:,:]
        tmp = tmp.transpose(3,2,1,0)

        return tmp

#######################################################################################
# h5grid class
#######################################################################################

def file_list(path=""):

   filelist = glob.glob(os.path.join(path,'*.h5'))
   files = []

   for file in filelist:
     f = os.path.basename(file)
     m = re.search('grid_n([0-9]{5,})\\.(h5)$', f)
     if m:
       files.append((int(m.group(1)), f))

   files.sort(key=lambda x: x[0])

   return files

class h5grid:

    def __init__(self,filename,path='./grids',mode='i',data_path=data,helm_table='helm_table_timmes_x2.dat',pig_table='401x401_pig_table_h2_offset.dat',
    NRHO=541,NT=201,NX=6,LOGRHOMIN=-12.0,LOGRHOMAX=15.0,LOGTMIN=3.0,LOGTMAX=13.0,XMIN=0.0,XMAX=0.723):
        if(mode=='n'):
            filename = os.path.join(path, 'grid_n{:05}.h5'.format(filename))
        elif(mode=='i'):
            filename = file_list(path=path)[filename][1]
        else:
          raise ValueError('Unknown mode' + str(mode),': mode must be n or i')

        filename = os.path.join(path, filename)
        self.grid = h5py.File(filename,"r")['grid']
        
        path0 = os.path.join(path, 'grid_n{:05}.h5'.format(0))
        f0 = h5py.File(path0,"r")
        self.grid0 = f0['grid']

        self.gamma_gas = self.grid0['gamma_ad'][()]
        self.mub = self.grid0['mu'][()]
        self.x1l = self.grid0['x1l'][()]
        self.x1u = self.grid0['x1u'][()]
        self.x2l = self.grid0['x2l'][()]
        self.x2u = self.grid0['x2u'][()]
        self.x3l = self.grid0['x3l'][()]
        self.x3u = self.grid0['x3u'][()]
        self.sdims = self.grid0['sdims'][()]
        self.nx1 = self.grid0['nx1'][()]
        self.nx2 = self.grid0['nx2'][()]
        self.nx3 = self.grid0['nx3'][()]
        self.has_is_flattened = 'is_flattened' in self.grid

        

        self.advect_yeiabar = self.grid0.attrs['advect_yeiabar'].decode('ASCII')
        self.advect_species = self.grid0.attrs['advect_species'].decode('ASCII')
        self.use_prad = self.grid0.attrs['use_prad'].decode('ASCII')
        self.use_helmholtz = self.grid0.attrs['use_helmholtz'].decode('ASCII')
        try:
         self.use_coulomb_corrections = self.grid0.attrs['use_coulomb_corrections'].decode('ASCII')
        except:
         self.use_coulomb_corrections = 'false'
        try:
         self.use_pig = self.grid0.attrs['use_pig'].decode('ASCII')
        except:
         self.use_pig = 'false'
        try:
         self.use_pig_xvar = self.grid0.attrs['use_pig_xvar'].decode('ASCII')
        except:
         self.use_pig_xvar = 'false'

        try:
         self.use_gravity_solver = self.grid0.attrs['use_gravity_solver'].decode('ASCII')
        except:
         self.use_gravity_solver = 'false'
        try:
         self.use_internal_boundaries = self.grid0.attrs['use_internal_boundaries'].decode('ASCII')
        except:
         self.use_internal_boundaries = 'false'
        self.geometry = self.grid0.attrs['geometry-type'].decode('ASCII')
        if(self.geometry!='cartesian') or (self.use_internal_boundaries=='true'):
           self.r_coords = self.grid0['r'][()]
        else:
           self.r_coords =  self.grid0['coords'][:,:,:,1]
           
        try:
         self.A = np.array(self.grid0['A'][()])
         self.Z = np.array(self.grid0['Z'][()])
         self.nspecies = len(self.A)
         self.name_species = [s.decode('utf-8') for s in self.grid0.attrs['name_species']]
        except:
         try:
          self.A = np.array(self.grid0['A'][()])
          self.Z = np.array(self.grid0['Z'][()])
          self.nspecies = len(self.A)
          self.name_species = [s.decode('utf-8').rstrip() for s in self.grid0['name_species'][:]]
         except:
          self.A = 'mass numbers not available'
          self.Z = 'charge numbers not available'
          self.nspecies = 'species not available'
          self.name_species = 'species not avaialble'

        try:
          self.name_reacs = [s.decode('utf-8') for s in self.grid0.attrs['name_reacs']]
          self.nreacs = len(self.name_reacs)
        except:
          try:
           self.name_reacs = [s.decode('utf-8').rstrip() for s in self.grid0['name_reacs'][:]] 
           self.nreacs = len(self.name_reacs)
          except:
           self.name_reacs = 'nuclear reactions not available'

        try: 
         self.update_kappa = self.grid0.attrs['update_kappa'].decode('ASCII')
        except:
         self.update_kappa = 'false'

        self.i_rho = 0
        self.i_vx1 = 1
        self.i_vx2 = 2
        if(self.sdims==3):
         self.i_vx3 = 3
        else:
         self.i_vx3 = 2
        self.i_p = self.i_vx3 + 1
        self.i_as1 = self.i_p + 1

        if(self.advect_yeiabar=='true'):
         self.i_ye = self.i_as1
         self.i_iabar = self.i_ye + 1

        if(self.advect_species=='true'):
          self.i_X1 = self.i_as1 

        helm_table_path = os.path.join(data_path, helm_table)
        pig_table_path = os.path.join(data_path, pig_table)

        if(self.use_pig=='true' or self.use_pig_xvar=='true'):
         table_path = pig_table_path
        else:
         table_path = helm_table_path

        if(self.use_pig_xvar=='true'):

          eos_key = (table_path, NRHO, NT, NX, LOGRHOMIN, LOGRHOMAX, LOGTMIN, LOGTMAX, XMIN, XMAX)
          if eos_key in _EOS_TABLE_CACHE:
           self.eos_table = _EOS_TABLE_CACHE[eos_key]
          else:
           self.eos_table = eos_fort.eos_fort_mod.load_table_pxvar(table_path,NRHO,NT,NX,
           LOGRHOMIN,LOGRHOMAX,LOGTMIN,LOGTMAX,XMIN,XMAX)
           _EOS_TABLE_CACHE[eos_key] = self.eos_table
 
        else:

          eos_key = (table_path, NRHO, NT, LOGRHOMIN, LOGRHOMAX, LOGTMIN, LOGTMAX)
          if eos_key in _EOS_TABLE_CACHE:
           self.eos_table = _EOS_TABLE_CACHE[eos_key]
          else:
           self.eos_table = eos_fort.eos_fort_mod.load_table(table_path,NRHO,NT,
           LOGRHOMIN,LOGRHOMAX,LOGTMIN,LOGTMAX)
           _EOS_TABLE_CACHE[eos_key] = self.eos_table
       
        self.eos_evaluated = False
       
        self.eos_mode = ['ideal']

        if (self.use_prad=='true'):
            self.eos_mode = ['ideal','radiation']

        if (self.use_helmholtz=='true'):
            if(self.use_coulomb_corrections=='true'):
             self.eos_mode = ['ions', 'radiation', 'elepos','coulomb']
            else:
             self.eos_mode = ['ions','radiation','elepos']

        if(self.use_pig=='true'):
          self.eos_mode = ['radiation','pig']

        if(self.use_pig_xvar=='true'):
          self.eos_mode = ['radiation','pig_xvar']

        try:
         self.time = self.grid['time'][()]
        except:
         print("'time' not in output")

        try:
         self.dt = self.grid['dt'][()]
        except:
         print("'dt' not in output")

        try:
         self.step = self.grid['step'][()]
        except:
         print("'step' not in output")

    def coords(self,ix=-1,iy=-1,iz=-1):
        return self.vec4d(self.grid0['coords'],ix=ix,iy=iy,iz=iz)
 
    def r(self,ix=-1,iy=-1,iz=-1):
        return self.vec3d(self.r_coords,ix=ix,iy=iy,iz=iz)
 
    def vol(self,ix=-1,iy=-1,iz=-1):
        return self.vec3d(self.grid0['vol'],ix=ix,iy=iy,iz=iz)
 
    def kappa(self,ix=-1,iy=-1,iz=-1):
        if(self.update_kappa=='true'):
         return self.vec3d(self.grid['kappa'],ix=ix,iy=iy,iz=iz)
        else:
         return self.vec3d(self.grid0['kappa'],ix=ix,iy=iy,iz=iz)

    def flattened(self,ix=-1,iy=-1,iz=-1,as_bool=True):
      if not self.has_is_flattened:
        raise KeyError('is_flattened not available in this output')

      flattened = self.vec3d(self.grid['is_flattened'],ix=ix,iy=iy,iz=iz)

      if as_bool:
        return flattened > 0.0

      return flattened
 
    def rho(self,ix=-1,iy=-1,iz=-1):
        return self.vec3d(self.grid['prim'][:,:,:,self.i_rho],ix=ix,iy=iy,iz=iz)

    def vel(self,ix=-1,iy=-1,iz=-1):
        return self.vec4d(self.grid['prim'][:,:,:,self.i_vx1:self.i_vx3+1],ix=ix,iy=iy,iz=iz)

    def mom(self,ix=-1,iy=-1,iz=-1):
        return self.rho(ix=ix,iy=iy,iz=iz)*self.vel(ix=ix,iy=iy,iz=iz)

    def abs_vel(self,ix=-1,iy=-1,iz=-1):
        return np.sqrt(np.sum(self.vel(ix=ix,iy=iy,iz=iz)**2,axis=0))
 
    def vr(self,ix=-1,iy=-1,iz=-1):

      vel = self.vel(ix=ix,iy=iy,iz=iz)
      coords = self.coords(ix=ix,iy=iy,iz=iz)

      if(self.geometry!='cartesian'):
       vr = vel[0]
      elif(self.geometry=='cartesian') and (self.use_internal_boundaries=='true'):
       r = self.r(ix=ix,iy=iy,iz=iz)
       if(self.sdims==2):
         vr = (coords[0]*vel[0]+coords[1]*vel[1])/r
       if(self.sdims==3):
         vr = (coords[0]*vel[0]+coords[1]*vel[1]+coords[2]*vel[2])/r
      else:
       vr = vel[1]

      return vr
 
    def vh(self,ix=-1,iy=-1,iz=-1):

     vr = self.vr(ix=ix,iy=iy,iz=iz)
     vabs = self.abs_vel(ix=ix,iy=iy,iz=iz)
     return np.sqrt(vabs*vabs-vr*vr)

    def P(self,ix=-1,iy=-1,iz=-1):
        return self.vec3d(self.grid['prim'][:,:,:,self.i_p],ix=ix,iy=iy,iz=iz)

    def T(self,ix=-1,iy=-1,iz=-1):
        return self.vec3d(self.grid['temp'],ix=ix,iy=iy,iz=iz)
 
    def asc(self,ix=-1,iy=-1,iz=-1):
        return self.vec4d(self.grid['prim'][:,:,:,self.i_as1:],ix=ix,iy=iy,iz=iz)

    def X_species(self,ix=-1,iy=-1,iz=-1):
        return self.vec4d(self.grid['prim'][:,:,:,self.i_X1:self.i_X1+self.nspecies],ix=ix,iy=iy,iz=iz)

    def ye(self,ix=-1,iy=-1,iz=-1):

        if(self.advect_yeiabar=='true'):
         return self.vec3d(self.grid['prim'][:,:,:,self.i_ye],ix=ix,iy=iy,iz=iz)
        elif(self.advect_species=='true'):
          X = self.X_species(ix=ix,iy=iy,iz=iz)
          ye = 0.0
          for i in range(self.nspecies):
            ye += X[i]*self.Z[i]/self.A[i]
          return ye
        else:
          if(self.use_pig=='true'):
           return np.ones_like(self.rho(ix=ix,iy=iy,iz=iz))
          else:
           return np.ones_like(self.rho(ix=ix,iy=iy,iz=iz))*0.5

    def abar(self,ix=-1,iy=-1,iz=-1):

        if(self.advect_yeiabar=='true'):
         return 1.0/self.vec3d(self.grid['prim'][:,:,:,self.i_iabar],ix=ix,iy=iy,iz=iz)
        elif(self.advect_species=='true'):
          X = self.X_species(ix=ix,iy=iy,iz=iz)
          iabar = 0.0
          for i in range(self.nspecies):
            iabar += X[i]/self.A[i]
          return 1.0/iabar
        else:
          if(self.use_pig=='true'):
           return np.ones_like(self.rho(ix=ix,iy=iy,iz=iz))
          elif(self.use_pig_xvar=='true'):
           return self.asc(ix=ix,iy=iy,iz=iz)[0]
          else:
           return np.ones_like(self.rho(ix=ix,iy=iy,iz=iz))*(self.mub/(1.0-self.mub/2.0))

    def zbar(self,ix=-1,iy=-1,iz=-1):

        abar = self.abar(ix=ix,iy=iy,iz=iz) 
        ye = self.ye(ix=ix,iy=iy,iz=iz)
        return ye*abar
    
    def mu(self,ix=-1,iy=-1,iz=-1):

        if(self.use_pig=='true' or self.use_pig_xvar=='true'):
         rho = self.rho(ix=ix,iy=iy,iz=iz) 
         T = self.T(ix=ix,iy=iy,iz=iz)
         P = self.P(ix=ix,iy=iy,iz=iz)
         mu = (rho*CONST_RGAS*T)/(P-CONST_RAD*T**4/3.0)
        else:
         abar = self.abar(ix=ix,iy=iy,iz=iz)
         zbar = self.zbar(ix=ix,iy=iy,iz=iz)
         mu = abar / (zbar+1.0)
        return mu

    def nus(self,ix=-1,iy=-1,iz=-1):
        return self.vec3d(self.grid0['nus'],ix=ix,iy=iy,iz=iz)

    def eta(self,ix=-1,iy=-1,iz=-1):
        return self.vec3d(self.grid0['eta'],ix=ix,iy=iy,iz=iz)
 
    def bfield(self,ix=-1,iy=-1,iz=-1):
        return self.vec4d(self.grid['bfield'],ix=ix,iy=iy,iz=iz)
 
    def br(self,ix=-1,iy=-1,iz=-1):

      b = self.bfield(ix=ix,iy=iy,iz=iz)
      coords = self.coords(ix=ix,iy=iy,iz=iz)

      if(self.geometry!='cartesian'):
       br = b[0]
      elif(self.geometry=='cartesian') and (self.use_internal_boundaries=='true'):
       r = self.r(ix=ix,iy=iy,iz=iz)
       if(self.sdims==2):
         br = (coords[0]*b[0]+coords[1]*b[1])/r
       if(self.sdims==3):
         br = (coords[0]*b[0]+coords[1]*b[1]+coords[2]*b[2])/r
      else:
       br = b[1]

      return br
 
    def bh(self,ix=-1,iy=-1,iz=-1):

     br = self.br(ix=ix,iy=iy,iz=iz)
     babs = self.abs_bfield(ix=ix,iy=iy,iz=iz)
     return np.sqrt(babs*babs-br*br)

    def emag(self,ix=-1,iy=-1,iz=-1):
        return 0.5*np.sum(self.bfield(ix=ix,iy=iy,iz=iz)**2,axis=0)
 
    def abs_bfield(self,ix=-1,iy=-1,iz=-1):
        return np.sqrt(2.0*self.emag(ix=ix,iy=iy,iz=iz))
   
    def edot_reacs(self,ix=-1,iy=-1,iz=-1):
        return self.vec4d(self.grid['edot_nuc'],ix=ix,iy=iy,iz=iz)[:self.nreacs]
 
    def dXdt(self,ix=-1,iy=-1,iz=-1):
        return self.vec4d(self.grid['X_species_dot'],ix=ix,iy=iy,iz=iz)[:self.nspecies]
   
    def edot_nuc(self,ix=-1,iy=-1,iz=-1):
        return np.sum(self.edot_reacs(ix=ix,iy=iy,iz=iz),axis=0)

    def neuloss(self,ix=-1,iy=-1,iz=-1):
        return self.vec4d(self.grid['edot_nuc'],ix=ix,iy=iy,iz=iz)[-1]

    def grav(self,ix=-1,iy=-1,iz=-1):

        if(self.use_gravity_solver=='true'):
         return self.vec4d(self.grid['grav'],ix=ix,iy=iy,iz=iz)       
        else:
         return self.vec4d(self.grid0['grav'],ix=ix,iy=iy,iz=iz)

    def phipot(self,ix=-1,iy=-1,iz=-1):

        if(self.use_gravity_solver=='true'):
         return self.vec3d(self.grid['phi_cc'],ix=ix,iy=iy,iz=iz)       
        else:
         return self.vec3d(self.grid0['phi_cc'],ix=ix,iy=iy,iz=iz)       

    def epot(self,ix=-1,iy=-1,iz=-1):
        return self.rho(ix=ix,iy=iy,iz=iz)*self.phipot(ix=ix,iy=iy,iz=iz)       

    def eint(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.gamma_gas,eos_mode=self.eos_mode)
         self.eos_evaluated = True

        return self.full[id_E]

    def enthalpy(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        eint = self.eint(ix=ix,iy=iy,iz=iz)
        P = self.P(ix=ix,iy=iy,iz=iz)
        return eint/rho+P
 
    def ekin(self,ix=-1,iy=-1,iz=-1):

        vel = self.vel(ix=ix,iy=iy,iz=iz)
        rho = self.rho(ix=ix,iy=iy,iz=iz)

        return 0.5*rho*np.sum(vel**2,axis=0)
 
    def etot(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        eint = self.eint(ix=ix,iy=iy,iz=iz)
        ekin = self.ekin(ix=ix,iy=iy,iz=iz)
        try:
         epot = self.epot(ix=ix,iy=iy,iz=iz)
        except:
         epot = 0.0
        try:
         emag = self.emag(ix=ix,iy=iy,iz=iz)
        except:
         emag = 0.0

        return rho*eint + ekin + epot + emag

    def sound(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.gamma_gas,eos_mode=self.eos_mode)
         self.eos_evaluated = True

        return self.full[id_sound]

    def mach(self,ix=-1,iy=-1,iz=-1):
        return self.abs_vel(ix=ix,iy=iy,iz=iz)/self.sound(ix=ix,iy=iy,iz=iz)

    def mach_vec(self,ix=-1,iy=-1,iz=-1):
        return self.vel(ix=ix,iy=iy,iz=iz)/self.sound(ix=ix,iy=iy,iz=iz)

    def cp(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.gamma_gas,eos_mode=self.eos_mode)
         self.eos_evaluated = True

        return self.full[id_cp]

    def cv(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.gamma_gas,eos_mode=self.eos_mode)
         self.eos_evaluated = True

        return self.full[id_cv]

    def nabla_ad(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.gamma_gas,eos_mode=self.eos_mode)
         self.eos_evaluated = True

        return self.full[id_nabla_ad]
    
    def bvf2(self,ix=-1,iy=-1,iz=-1):
        g = self.grav(ix=ix,iy=iy,iz=iz)
        g_mag = np.sqrt(np.sum(g**2,axis=0))
        P = self.P(ix=ix,iy=iy,iz=iz)
        dP_dr = self.grad_r(P,ix=ix,iy=iy,iz=iz)
        delta = self.delta(ix=ix,iy=iy,iz=iz)
        phi = self.phi(ix=ix,iy=iy,iz=iz)
        Hp = -P/dP_dr
        nabla_ad = self.nabla_ad(ix=ix,iy=iy,iz=iz)
        nabla = self.nabla(ix=ix,iy=iy,iz=iz)
        nabla_mu = self.nabla_mu(ix=ix,iy=iy,iz=iz)

        bvf2 = (g_mag*delta/Hp)*(nabla_ad-nabla+phi*nabla_mu/delta)
        return bvf2 
    
    def bvf(self,ix=-1,iy=-1,iz=-1):
        bvf2 = self.bvf2(ix=ix,iy=iy,iz=iz)
        return np.real(np.sqrt(bvf2+0j))

    def s(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.gamma_gas,eos_mode=self.eos_mode)
         self.eos_evaluated = True

        return self.full[id_s]

    def delta(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.gamma_gas,eos_mode=self.eos_mode)
         self.eos_evaluated = True

        return self.full[id_delta]

    def phi(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.gamma_gas,eos_mode=self.eos_mode)
         self.eos_evaluated = True

        return self.full[id_phi]

    def gamma1(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.gamma_gas,eos_mode=self.eos_mode)
         self.eos_evaluated = True

        return self.full[id_gam1]

    def gamma2(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.gamma_gas,eos_mode=self.eos_mode)
         self.eos_evaluated = True

        return self.full[id_gam2]

    def gamma3(self,ix=-1,iy=-1,iz=-1):

        rho = self.rho(ix=ix,iy=iy,iz=iz)
        T = self.T(ix=ix,iy=iy,iz=iz)
        abar = self.abar(ix=ix,iy=iy,iz=iz)
        zbar = self.zbar(ix=ix,iy=iy,iz=iz)

        if(not self.eos_evaluated):
         self.full = rhoT_given(self.eos_table,rho,T,abar=abar,zbar=zbar,
         gamma_ideal=self.gamma_gas,eos_mode=self.eos_mode)
         self.eos_evaluated = True

        return self.full[id_gam3]

    def edot(self,ix=-1,iy=-1,iz=-1):
        try:
         return self.vec3d(self.grid['edot'],ix=ix,iy=iy,iz=iz)
        except:
         return self.vec3d(self.grid0['edot'],ix=ix,iy=iy,iz=iz)

    def nabla(self,ix=-1,iy=-1,iz=-1):
        dlnT = self.grad_r(np.log(self.T()),ix=ix,iy=iy,iz=iz)
        dlnP = self.grad_r(np.log(self.P()),ix=ix,iy=iy,iz=iz)
        nabla = dlnT/dlnP
        return nabla

    def nabla_mu(self,ix=-1,iy=-1,iz=-1):
        dlnP = self.grad_r(np.log(self.P()),ix=ix,iy=iy,iz=iz)
        dlnmu = self.grad_r(np.log(self.mu()),ix=ix,iy=iy,iz=iz)
        nabla_mu = dlnmu/dlnP
        return nabla_mu
    
    def ledoux_stability(self,relative = True, ix=-1,iy=-1,iz=-1):
         nabla = self.nabla(ix=ix,iy=iy,iz=iz)
         nabla_ad = self.nabla_ad(ix=ix,iy=iy,iz=iz)
         nabla_mu = self.nabla_mu(ix=ix,iy=iy,iz=iz)
         delta = self.delta(ix=ix,iy=iy,iz=iz)
         phi = self.phi(ix=ix,iy=iy,iz=iz)
         stability = nabla_ad + phi/delta*nabla_mu - nabla
         if relative:
             stability = stability / abs(nabla_ad)
         return stability

    def vec3d(self,vec,ix=-1,iy=-1,iz=-1):

        if(self.sdims==2):
         ix = -1
         iy = -1
         iz =  0

        self.ix = ix
        self.iy = iy
        self.iz = iz

        if(ix>=0):
          tmp = vec[:,:,ix]
          tmp = tmp.transpose(1,0)
        elif(iy>=0):
          tmp = vec[:,iy,:]
          tmp = tmp.transpose(1,0)
        elif(iz>=0):
          tmp = vec[iz,:,:]
          tmp = tmp.transpose(1,0)
        else:
          tmp = vec[:,:,:]
          tmp = tmp.transpose(2,1,0)

        return tmp

    def vec4d(self,vec,ix=-1,iy=-1,iz=-1):

        if(self.sdims==2):
          ix = -1
          iy = -1
          iz =  0

        self.ix = ix
        self.iy = iy
        self.iz = iz

        if(ix>=0):
          tmp = vec[:,:,ix,:]
          tmp = tmp.transpose(2,1,0)
        elif(iy>=0):
          tmp = vec[:,iy,:,:]
          tmp = tmp.transpose(2,1,0)
        elif(iz>=0):
          tmp = vec[iz,:,:,:]
          tmp = tmp.transpose(2,1,0)
        else:
          tmp = vec[:,:,:,:]
          tmp = tmp.transpose(3,2,1,0)

        return tmp
 
    def vec5d(self,vec,ix=-1,iy=-1,iz=-1):

        if(self.sdims==2):
          ix = -1
          iy = -1
          iz =  0

        self.ix = ix
        self.iy = iy
        self.iz = iz

        if(ix>=0):
          tmp = vec[:,:,:,ix,:,:]
          tmp = tmp.transpose(3,2,1,0)
        elif(iy>=0):
          tmp = vec[:,iy,:,:,:]
          tmp = tmp.transpose(3,2,1,0)
        elif(iz>=0):
          tmp = vec[iz,:,:,:,:]
          tmp = tmp.transpose(3,2,1,0)
        else:
          tmp = vec[:,:,:,:,:]
          tmp = tmp.transpose(4,3,2,1,0)

        return tmp
 
    def evaluate_expression(self,expr):
      try:
        result = eval(expr)
        return result
      except Exception as e:
        return f"Error: {e}"

##############################################################################################
# helper functions
###############################################################################################

    def radial_profile(self,quant,ib_bins=None,slices=False,s1=-1,s2=-1,s3=-1):
        if ib_bins is None:
            ib_bins = int(self.nx1 * 0.5)
        if slices and self.sdims==3:
           if s1 >= 0:
               quant = quant[s1,:,:]
           elif s2 >= 0:
               quant = quant[:,s2,:]
           elif s3 >= 0:
                quant = quant[:,:,s3]
           elif (s1 < 0 and s2 < 0 and s3 < 0) or (s1 < 0 and s2 < 0) or (s1 < 0 and s3 < 0) or (s2 < 0 and s3 < 0):
               print('Too many slices specified for a 3D grid!')
        elif slices and self.sdims==2:
           print('Cannot take a 2D slice of a 2D grid!')
        if self.geometry=='cartesian':
            if self.use_internal_boundaries=='false':
                if self.sdims==2 or s3>=0:
                    r_profile = np.mean(quant,axis=0)
                elif s1>=0:
                    r_profile = np.mean(quant,axis=1)
                elif self.sdims==3:
                    print(quant.shape)
                    r_profile = np.mean(quant,axis=(0,2))
                elif s2>=0:
                    print('cannot compute radial profile for a slice with constant r')
            else:
                r_coord = self.r_coords
                rr = r_coord[int(self.nx3*0.5),int(self.nx2*0.5),int(self.nx1*0.5):]
                if s3 >= 0:
                    r_coord = r_coord[s3,:,:]
                    rr = r_coord[int(self.nx2*0.5),int(self.nx1*0.5):]
                elif s2 >= 0:
                    r_coord = r_coord[:,s2,:]
                    rr = r_coord[int(self.nx3*0.5),int(self.nx1*0.5):]
                elif s1 >= 0:
                    r_coord = r_coord[:,:,s1]
                    rr = r_coord[int(self.nx3*0.5),int(self.nx2*0.5):]
                r_min = 0
                r_max = abs(self.x1u - self.x1l)/2
                bin_walls = np.linspace(r_min, r_max, ib_bins + 1)
                radial_profile_bins = np.zeros(ib_bins)
                for i in range(len(radial_profile_bins)):
                    mask = (r_coord >= bin_walls[i]) & (r_coord < bin_walls[i+1])
                    if self.sdims == 2:  mask = mask[0,:,:]
                    radial_profile_bins[i] = np.mean(quant[mask])
                r_profile = interp1d(0.5 * (bin_walls[:-1] + bin_walls[1:]), radial_profile_bins,fill_value="extrapolate")(rr)
        elif self.geometry =='2d-polar' or self.geometry=='2d-spherical':
            r_profile = np.mean(quant,axis=1)
        elif self.geometry=='3d-spherical':
            if s1 >= 0:
               print('Cannot compute radial profile for a slice with constant r!')
            elif s2 >= 0 or s3 >= 0:
               r_profile = np.mean(quant,axis=1)
            else:
               r_profile = np.mean(quant,axis=(1,2))
        else: print('radial_profile is not implemented for this geometry!')
        return r_profile

    def r2raxis(self):
       if self.geometry=='cartesian':
          if self.use_internal_boundaries=='false':
             if self.sdims==3:
                raxis = self.coords(ix=-1,iy=-1,iz=-1)[1,0,:,0]
             elif self.sdims==2:
                raxis = self.coords(ix=-1,iy=-1,iz=-1)[1,0,:]
          if self.use_internal_boundaries=='true':
            raxis = self.r_coords[int(self.nx3*0.5),int(self.nx2*0.5),int(self.nx1*0.5):]
       elif self.geometry=='3d-spherical':
            raxis = self.r_coords[0,0,:]
       elif self.geometry=='2d-polar' or self.geometry=='2d-spherical':
            raxis = self.r_coords[0,0,:]
       else:
            print('r2raxis is not implemented for this geometry!')
            raxis = None
       return raxis
    
    def r2maxis(self):
        rr = self.r2raxis().copy()
        rho_radial = self.radial_profile(self.rho())
        if self.geometry=='cartesian':
           if self.use_internal_boundaries=='true':
              print('This is mass per unit lenght [g/cm^-1].')
              dx = abs(self.x1u - self.x1l)/self.nx1
              #dy = abs(self.x2u - self.x2l)/self.nx2
              mass = rho_radial * dx  * rr**2 * np.pi * 2
              mass_axis = np.cumsum(mass)
        else:
           print('r2maxis is not implemented for this geometry!')
        return mass_axis             
              
    def grad_r(self,data,ix=-1,iy=-1,iz=-1):
        if self.geometry=='cartesian':
           if self.use_internal_boundaries=='true':
                coords = self.coords(ix=self.ix,iy=self.iy,iz=self.iz)
                if self.sdims==3:
                    x = coords[0]
                    x_1d = x[:,0,0]
                    y = coords[1]
                    y_1d = y[0,:,0]
                    z = coords[2]
                    z_1d = z[0,0,:]
                    r_vec = np.array([x,y,z])
                    r_norm = self.r(ix=ix,iy=iy,iz=iz)
                    unit_r = r_vec / r_norm
                    grad_data_cartesian = np.gradient(data, x_1d, y_1d,z_1d)
                    grad_r = np.sum(unit_r * grad_data_cartesian, axis=0)
                if self.sdims==2:
                    x = coords[0]
                    x_1d = x[:,0]
                    y = coords[1]
                    y_1d = y[0,:]
                    r_vec = np.array([x,y])
                    r_norm = self.r(ix=ix,iy=iy,iz=iz)
                    unit_r = r_vec / r_norm
                    grad_data_cartesian = np.gradient(data, x_1d, y_1d)
                    grad_r = np.sum(unit_r * grad_data_cartesian, axis=0)
                if ix>=0:
                    grad_r = grad_r[ix,:,:]
                elif iy>=0:
                    grad_r = grad_r[:,iy,:]
                elif iz>=0:
                    grad_r = grad_r[:,:,iz]
           else:
                coords = self.coords(ix=self.ix,iy=self.iy,iz=self.iz)
                if self.sdims==3:
                    x = coords[0]
                    x_1d = x[:,0,0]
                    y = coords[1]
                    y_1d = y[0,:,0]
                    z = coords[2]
                    z_1d = z[0,0,:]
                    grad_data_cartesian = np.gradient(data, x_1d, y_1d, z_1d)
                    grad_r = grad_data_cartesian[1]
                if self.sdims==2:
                    x = coords[0]
                    x_1d = x[:,0]
                    y = coords[1]
                    y_1d = y[0,:]
                    grad_data_cartesian = np.gradient(data, x_1d, y_1d)
                    grad_r = grad_data_cartesian[1]
                if ix>=0:
                    grad_r = grad_r[ix,:,:]
                elif iy>=0:
                    grad_r = grad_r[:,iy,:]
                elif iz>=0:
                    grad_r = grad_r[:,:,iz]

        elif self.geometry=='2d-polar':
                r = self.r(ix=ix,iy=iy,iz=iz)[:,0]
                grad_r = np.gradient(data, r, axis=0)

        elif self.geometry=='2d-spherical':
                r = self.r(ix=ix,iy=iy,iz=iz)[:,0]
                grad_r = np.gradient(data, r, axis=0)

        elif self.geometry=='3d-spherical':
                r = self.r(ix=ix,iy=iy,iz=iz)[:,0,0]
                grad_r = np.gradient(data, r, axis=0)

        else:
            print('grad_r is not implemented for this geometry!')
            grad_r = None
        return grad_r
    
###############################################################################################
## Plotting functions
###############################################################################################

    def gridshow(self,out,ichx=ichx_g,ichy=ichy_g, \
    figdpi=500,figname=None, \
    axs=None, multiplot=False, show_cb=True,\
    x_lbl=None,y_lbl=None, \
    cb_lbl='',cb_pad=0.05,cb_size=cb_size_g,cb_pos='right', \
        time_in_days=True,coords_in_Rsun=True, \
    showfig=True, \
    Rstar=-1, \
    use_latex=False, \
    fontsize=fontsize, \
    **kwargs):

     label_fontsize = 1.1*fontsize
     legend_fontsize = 0.9*fontsize
     rcParams['font.size'] = fontsize
     rcParams['axes.titlesize'] = label_fontsize
     rcParams['axes.labelsize'] = label_fontsize
     rcParams['legend.fontsize'] = legend_fontsize
     rcParams["legend.labelspacing"] = 0.4
     rcParams['xtick.labelsize'] = fontsize
     rcParams['ytick.labelsize'] = fontsize
     rcParams['legend.frameon'] = True
     rcParams['legend.facecolor'] = 'white'
     rcParams['legend.framealpha'] = 0.8
     rcParams['legend.fancybox'] = True
     rcParams['legend.edgecolor'] = 'lightgray'
     rcParams['lines.linewidth'] = 1.
     rc('text', usetex=use_latex)
     rc('text.latex', preamble=r'\usepackage{txfonts}'+ r'\usepackage{bm}'+ r'\newcommand{\mach}[0]{\mathcal{M}}')

     if(showfig):
      ion()
     else:
      ioff()

     if axs is None:
        fig, axs = subplots(figsize=(ichx,ichy))
     else:
        fig = axs.figure

     coords = self.coords(ix=self.ix,iy=self.iy,iz=self.iz)

     if(self.geometry=='cartesian'):
      if(self.ix>=0):
       x = coords[1]
       y = coords[2]
       xlbl = r'$y$'
       ylbl = r'$z$'
      if(self.iy>=0):
       x = coords[0]
       y = coords[2]
       xlbl = r'$x$'
       ylbl = r'$z$'
     if(self.iz>=0):
       x = coords[0]
       y = coords[1]
       xlbl = r'$x$'
       ylbl = r'$y$'
 
     if(self.geometry=='2d-polar' or self.geometry=='2d-spherical'):
       x = coords[0]
       y = coords[1]
       xlbl = r'$x$'
       ylbl = r'$y$'
 
     if(self.geometry=='2d-cylindrical'):
       x = coords[0]
       y = coords[1]
       xlbl = r'$r$'
       ylbl = r'$z$'
 
     if(self.geometry=='3d-spherical'):
      if(self.ix>=0):
       x = coords[0]
       y = coords[1]
       xlbl = r'$x$'
       ylbl = r'$y$'
 
      if(self.iy>=0):
       x = coords[1]
       y = coords[0]
       xlbl = r'$y$'
       ylbl = r'$x$'
 
      if(self.iz>=0):
       x = np.sqrt(coords[0]**2+coords[1]**2)
       y = coords[2]
       xlbl = r'$\sqrt{x^2+y^2}$'
       ylbl = r'$z$'
 
     if(coords_in_Rsun):
      x /= CONST_RSUN
      y /= CONST_RSUN
      xlbl+=r'$\ [\mathrm{R}_\odot]$'
      ylbl+=r'$\ [\mathrm{R}_\odot]$'
     else:
      if(Rstar>0):
       x /= Rstar
       y /= Rstar
       xlbl+=r'$\ [\mathrm{R}_\star]$'
       ylbl+=r'$\ [\mathrm{R}_\star]$'
      else:
       xlbl+=r'$\ [\mathrm{cm}]$'
       ylbl+=r'$\ [\mathrm{cm}]$'

     im = axs.pcolormesh(x,y,out,shading='nearest',**kwargs)
     axs.axes.set_aspect('equal')

     if(x_lbl==None):
       x_lbl = xlbl
     if(y_lbl==None):
       y_lbl = ylbl

     axs.set_xlabel(x_lbl)
     axs.set_ylabel(y_lbl)

     if(time_in_days):
       axs.set_title(r'$t=%.3f\ [\mathrm{d}]$'%(self.time/86400.0))
     else:
      axs.set_title(r'$t=%.3f\ [\mathrm{s}]$'%(self.time))

     divider = make_axes_locatable(axs)
     cax = divider.append_axes(cb_pos,size=cb_size,pad=cb_pad)

     if(cb_pos=='left' or cb_pos=='right'):
      orientation='vertical'
     else:
      orientation='horizontal'

     if show_cb:
      cb = fig.colorbar(im,cax=cax,label=cb_lbl,orientation=orientation)
     else:
      cax.axis('off')

     if(figname!=None):
      savefig(figname,dpi=figdpi)

     if(showfig):
      show()
     elif(multiplot):
      pass
     else:
      close()

     rc('text', usetex=False)

     return fig,axs

    def radialshow(self,quant,ib_bins=None,slices=False,s1=-1,s2=-1,s3=-1, \
                    figdpi=500,figname=None, \
                    x_lbl=r'$r$',y_lbl='$q$', \
                    time_in_days=True,coords_in_Rsun=True, \
                    showfig=True, \
                    use_latex=False, \
                    fontsize=fontsize,ichx=ichx_g,ichy=ichy_g,**kwargs):
        if ib_bins is None:
            ib_bins = int(self.nx1 * 0.5)
        label_fontsize = 1.1*fontsize
        legend_fontsize = 0.9*fontsize
        rcParams['font.size'] = fontsize
        rcParams['axes.titlesize'] = label_fontsize
        rcParams['axes.labelsize'] = label_fontsize
        rcParams['legend.fontsize'] = legend_fontsize
        rcParams["legend.labelspacing"] = 0.4
        rcParams['xtick.labelsize'] = fontsize
        rcParams['ytick.labelsize'] = fontsize
        rcParams['legend.frameon'] = True
        rcParams['legend.facecolor'] = 'white'
        rcParams['legend.framealpha'] = 0.8
        rcParams['legend.fancybox'] = True
        rcParams['legend.edgecolor'] = 'lightgray'
        rcParams['lines.linewidth'] = 1.
        rc('text', usetex=use_latex)
        rc('text.latex', preamble=r'\usepackage{txfonts}'+ r'\usepackage{bm}'+ r'\newcommand{\mach}[0]{\mathcal{M}}')

        quant_r_profile = self.radial_profile(quant,ib_bins=ib_bins,slices=slices,s1=s1,s2=s2,s3=s3).copy()
        raxis = self.r2raxis().copy()

        if showfig:
           ion()
        else:
           ioff()
        
        fig, axs = subplots(figsize=(ichx,ichy))
        if(coords_in_Rsun==True):
           raxis /= CONST_RSUN
           x_lbl+=r'$\ [\mathrm{R}_\odot]$'
        else:
           x_lbl+=r'$\ [\mathrm{cm}]$'
        axs.plot(raxis,quant_r_profile,**kwargs)
        axs.set_xlabel(x_lbl)
        axs.set_ylabel(y_lbl)
        if(time_in_days):
           axs.set_title(r'$t=%.3f\ [\mathrm{d}]$'%(self.time/86400.0)) 
        else:
           axs.set_title(r'$t=%.3f\ [\mathrm{s}]$'%(self.time))
        
        if(figname!=None):
           savefig(figname,dpi=figdpi)
        if showfig:
            show()
        else:
            close()
            rc('text', usetex=False)
 
###############################################################################################
## Extract time profiles
###############################################################################################
       
def timeprof(expr,i1=0,i2=-1,delta=1,path=""):

    files = file_list(path=path)
    t = []
    out = []

    if(i2==-1):
     i2 = len(files)-1
    nfiles = i2+1-i1

    if(nfiles<=0):
     return np.array(t),np.array(out)

    indices = list(range(i1,i2+1,delta))
    niter = len(indices)

    if(niter==0):
     return np.array(t),np.array(out)

    # Compile once to avoid reparsing the same expression for each snapshot.
    code = compile(expr, '<timeprof_expr>', 'eval')

    ic = 0
    for i in indices:
     print('reading snapshot # %d | advance: %.2f'%(i,ic/niter ))
     grid = h5grid(i,path=path)
     time = grid.time
     try:
      out.append(eval(code, {}, {'self': grid, 'np': np, 'scipy': scipy}))
     except Exception as e:
      out.append(f"Error: {e}")
     t.append(time)
     ic += 1

    t = np.array(t)
    out = np.array(out)

    return t,out

