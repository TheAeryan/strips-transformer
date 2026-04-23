

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(on b1 b5)
(ontable b2)
(on b3 b6)
(on b4 b3)
(on b5 b2)
(ontable b6)
(ontable b7)
(clear b1)
(clear b4)
(clear b7)
)

(:goal
(and
(on b1 b2)
(on b2 b3)
(on b5 b6)
(on b6 b7)
(on b7 b4))
)
)


