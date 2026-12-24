import csv
import statistics
import argparse
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

p=argparse.ArgumentParser()
p.add_argument('directory')
a=p.parse_args()
root=Path(a.directory)
rows=list(csv.DictReader((root/'measurements.csv').open()))
scenarios=['baseline','worker_crash','severe_loss','delayed_acks']
labels=['Baseline','Worker crash','10% loss','150 ms delay']
metrics=[('total_completion_time_s','Completion time (s)','completion_time.png'),
         ('reassigned_task_count','Tasks reassigned','reassigned_tasks.png'),
         ('duplicate_results_dropped','Duplicate results dropped','duplicate_results.png'),
         ('worker_idle_time_ms','Total worker idle time (ms)','worker_idle_time.png')]
for metric,ylabel,name in metrics:
    values=[[float(row[metric]) for row in rows if row['scenario']==s] for s in scenarios]
    fig,ax=plt.subplots(figsize=(8,4.7))
    med=[statistics.median(v) for v in values]
    low=[m-min(v) for m,v in zip(med,values)]
    high=[max(v)-m for m,v in zip(med,values)]
    bars=ax.bar(labels,med,yerr=[low,high],capsize=5,color='#4472A8',edgecolor='#24466A')
    ax.set_ylabel(ylabel)
    ax.set_title(ylabel+' by scenario (median and min/max)')
    ax.set_ylim(bottom=0)
    if max(med+high+[0])>0: ax.margins(y=.16)
    ax.grid(axis='y',alpha=.25)
    ax.set_axisbelow(True)
    for bar,m,h in zip(bars,med,high):
        ax.annotate(f'{m:.2f}' if metric=='total_completion_time_s' else f'{m:.0f}',
                    (bar.get_x()+bar.get_width()/2,m+h),xytext=(0,5),textcoords='offset points',ha='center',fontsize=9)
    fig.text(.5,.01,'Mode: '+rows[0]['mode']+' | '+str(len(values[0]))+' runs per scenario',ha='center',fontsize=9)
    fig.tight_layout(rect=[0,.035,1,1])
    fig.savefig(root/name,dpi=150)
    plt.close(fig)
