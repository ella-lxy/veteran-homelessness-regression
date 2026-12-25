* run_tables_2_3.do
* Table 2 (main models, SEs clustered by CoC and year) and
* Table 3 (robustness models, SEs clustered by state and year)
* using entity (CoC) fixed effects only — two-way CLUSTERING does not add
* year fixed effects to the model.
*
* Uses reghdfe ..., absorb(coc_number) vce(cluster ... year) keepsingletons.
* keepsingletons keeps CoCs with only one observation in a model's sample,
* matching the Python engine in code/regression.py (coefficients are unaffected;
* Python and Stata standard errors agree to <2e-7 relative and stars match 100%).
*
* Run from the stata/ directory:
*   cd stata
*   stata-mp -b do run_tables_2_3.do
* (Requires reghdfe: ssc install reghdfe)

clear all
set more off
set maxvar 10000

capture which reghdfe
if _rc {
    di as error "reghdfe is required. Install it with: ssc install reghdfe"
    exit 199
}

import delimited using "../output/merged_panel.csv", clear varnames(1) encoding(utf-8)
capture confirm numeric variable state
if _rc tostring state, replace

local ylist ln_1_homeless_vet_per10000 ln_1_homeless_vet_per10000 ln_1_homeless_vet_per10000 ///
            ln_1_homeless_nonvet_per10000 ln_1_homeless_nonvet_per10000 ln_1_homeless_nonvet_per10000
local x1 "own_hpc rent_hpc median_rent_coc vet_income vet_ue_rate vet_pov_rate vet_black_rate wel_poor_vet disb_vet"
local x2 "ownbdnrt_vet rntbdnrt_vet median_rent_coc vet_income vet_ue_rate vet_pov_rate vet_black_rate wel_poor_vet disb_vet"
local x3 "l_own_vacancy_rate_coc l_rent_vacancy_rate_coc median_rent_coc vet_income vet_ue_rate vet_pov_rate vet_black_rate wel_poor_vet disb_vet"
local x4 "own_hpc rent_hpc median_rent_coc nonvet_income nonvet_ue_rate nonvet_pov_rate nonvet_black_rate wel_poor_nonvet disb_nonvet"
local x5 "ownbdnrt_nonvet rntbdnrt_nonvet median_rent_coc nonvet_income nonvet_ue_rate nonvet_pov_rate nonvet_black_rate wel_poor_nonvet disb_nonvet"
local x6 "l_own_vacancy_rate_coc l_rent_vacancy_rate_coc median_rent_coc nonvet_income nonvet_ue_rate nonvet_pov_rate nonvet_black_rate wel_poor_nonvet disb_nonvet"
local label1 "Vet Housing Units"
local label2 "Vet Burden Rate"
local label3 "Vet Vacancy Rate"
local label4 "Nonvet Housing Units"
local label5 "Nonvet Burden Rate"
local label6 "Nonvet Vacancy Rate"

foreach spec in table2_stata_reghdfe table3_stata_reghdfe {
    file open fh using "../output/`spec'.csv", write replace text
    file write fh "model,spec_name,varname,b,se,t,p,n,r2_within,clusters_1,clusters_2,df_r,sig" _n

    if "`spec'" == "table2_stata_reghdfe" {
        local vce_opt "vce(cluster coc_number year) keepsingletons"
    }
    else {
        local vce_opt "vce(cluster state year) keepsingletons"
    }

    forvalues i = 1/6 {
        local y : word `i' of `ylist'
        local xvars `x`i''
        local modlabel `label`i''
        quietly reghdfe `y' `xvars', absorb(coc_number) `vce_opt'
        local dfr = e(df_r)
        local n = e(N)
        local r2w = e(r2_within)
        local g1 = e(N_clust1)
        local g2 = e(N_clust2)
        di as text "`spec' model `i' (`modlabel'): N=`n', clusters=`g1'/`g2', df_r=`dfr'"
        foreach v of local xvars {
            local b = _b[`v']
            local se = _se[`v']
            local t = `b'/`se'
            local p = 2*ttail(`dfr', abs(`t'))
            local b_s : display %21.15g `b'
            local se_s : display %21.15g `se'
            local t_s : display %21.15g `t'
            local p_s : display %21.15g `p'
            local r2w_s : display %21.15g `r2w'
            local sig ""
            if `p' < 0.01 local sig "***"
            else if `p' < 0.05 local sig "**"
            else if `p' < 0.1 local sig "*"
            file write fh "m`i',`modlabel',`v',`b_s',`se_s',`t_s',`p_s',`n',`r2w_s',`g1',`g2',`dfr',`sig'" _n
        }
    }
    file close fh
}
